"""Relevant-fragment retrieval: hybrid lexical + vector search and reranking.

The lexical stage is BM25 over stored chunk contents. The optional semantic
stage queries the Qdrant vector index; both rankings are merged with
Reciprocal Rank Fusion and re-ordered by a reranker before the final
document-diversity and top-k cut. Every stage degrades gracefully: when the
vector index is unavailable the service still answers with lexical results.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.scope import is_group_scope
from app.integrations.embeddings import Embedder, EmbeddingError
from app.integrations.qdrant import QdrantClient, QdrantError
from app.knowledge.search import BM25Index
from app.models.knowledge import KnowledgeChunk
from app.repositories.knowledge import KnowledgeRepository

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RetrievedFragment:
    """A chunk selected for the answer context."""

    chunk: KnowledgeChunk
    score: float


class Reranker(Protocol):
    """Second-stage reranking interface (see ``app.services.rerank``)."""

    async def rerank(
        self, query: str, fragments: list[RetrievedFragment]
    ) -> list[RetrievedFragment]:
        """Return the fragments re-ordered (and re-scored) by relevance."""
        ...


def select_diverse(
    fragments: Sequence[RetrievedFragment],
    limit: int,
    max_per_document: int,
) -> list[RetrievedFragment]:
    """Keep the best fragments while spreading them over source documents."""
    per_document: dict[int, int] = {}
    selected: list[RetrievedFragment] = []
    for fragment in fragments:
        document_id = fragment.chunk.document_id
        if per_document.get(document_id, 0) >= max_per_document:
            continue
        per_document[document_id] = per_document.get(document_id, 0) + 1
        selected.append(fragment)
        if len(selected) >= limit:
            break
    return selected


def fuse_rankings(*rankings: Sequence[RetrievedFragment], k: int = 60) -> list[RetrievedFragment]:
    """Merge one or more ranked fragment lists with Reciprocal Rank Fusion.

    Each fragment accumulates ``1 / (k + rank)`` per ranking it appears in;
    the fused score is rank-based, so score scales of different stages do not
    need calibration. Ties keep the earliest first-seen order.
    """
    scores: dict[int, float] = {}
    seen_order: dict[int, int] = {}
    fragments: dict[int, RetrievedFragment] = {}
    for ranking in rankings:
        for position, fragment in enumerate(ranking, start=1):
            chunk_id = fragment.chunk.id
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (k + position)
            seen_order.setdefault(chunk_id, len(seen_order))
            fragments.setdefault(chunk_id, fragment)
    ordered = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], seen_order[chunk_id]))
    return [
        RetrievedFragment(chunk=fragments[chunk_id].chunk, score=scores[chunk_id])
        for chunk_id in ordered
    ]


class KnowledgeRetrievalService:
    """Lexical (BM25) ranking of chunks of one enterprise scope."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        top_k: int = 8,
        max_chunks_per_document: int = 3,
        min_score: float = 0.01,
    ) -> None:
        self._repository = repository
        self._top_k = top_k
        self._max_chunks_per_document = max_chunks_per_document
        self._min_score = min_score

    async def find(
        self,
        enterprise_id: str,
        query: str,
        limit: int | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[RetrievedFragment]:
        """Rank matching chunks by BM25 without document-diversity capping."""
        query = query.strip()
        if not query:
            return []

        chunks = await self._repository.list_chunks(
            None if is_group_scope(enterprise_id) else enterprise_id,
            document_ids=document_ids,
        )
        if not chunks:
            return []

        index = BM25Index([chunk.content for chunk in chunks])
        hits = index.search(query, limit=limit)
        return [
            RetrievedFragment(chunk=chunks[hit.index], score=float(hit.score))
            for hit in hits
            if hit.score >= self._min_score
        ]

    async def search(
        self,
        enterprise_id: str,
        query: str,
        top_k: int | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[RetrievedFragment]:
        """Rank chunks and keep several documents in the context."""
        limit = top_k or self._top_k
        fragments = await self.find(enterprise_id, query, document_ids=document_ids)
        return select_diverse(fragments, limit, self._max_chunks_per_document)


class VectorSearchStage:
    """Semantic stage: embed the query and fetch nearest chunks from Qdrant."""

    def __init__(
        self,
        qdrant: QdrantClient,
        embedder: Embedder,
        repository: KnowledgeRepository,
    ) -> None:
        self._qdrant = qdrant
        self._embedder = embedder
        self._repository = repository

    async def search(
        self,
        enterprise_id: str,
        query: str,
        limit: int,
        document_ids: Sequence[int] | None = None,
    ) -> list[RetrievedFragment]:
        """Return vector-nearest fragments; empty list on any backend failure."""
        try:
            (vector,) = await self._embedder.embed([query])
            enterprise_ids = None if is_group_scope(enterprise_id) else [enterprise_id]
            hits = await self._qdrant.search(
                vector,
                limit=limit,
                enterprise_ids=enterprise_ids,
                document_ids=list(document_ids) if document_ids is not None else None,
            )
            if not hits:
                return []
            stored = await self._repository.get_chunks_by_ids([hit.id for hit in hits])
            by_id = {chunk.id: chunk for chunk in stored}
            return [
                RetrievedFragment(chunk=by_id[hit.id], score=hit.score)
                for hit in hits
                if hit.id in by_id
            ]
        except (EmbeddingError, QdrantError) as exc:
            logger.warning("Vector search unavailable, using lexical results only: %s", exc)
            return []


class HybridRetrievalService:
    """Fuse lexical and vector candidates, rerank, then apply the final cut."""

    def __init__(
        self,
        lexical: KnowledgeRetrievalService,
        reranker: Reranker,
        vector: VectorSearchStage | None = None,
        top_k: int = 8,
        max_chunks_per_document: int = 3,
        candidates: int = 20,
        rrf_k: int = 60,
    ) -> None:
        self._lexical = lexical
        self._vector = vector
        self._reranker = reranker
        self._top_k = top_k
        self._max_chunks_per_document = max_chunks_per_document
        self._candidates = candidates
        self._rrf_k = rrf_k

    async def search(
        self,
        enterprise_id: str,
        query: str,
        top_k: int | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[RetrievedFragment]:
        """Run the hybrid pipeline for one enterprise scope."""
        query = query.strip()
        if not query:
            return []
        limit = top_k or self._top_k
        pool = max(self._candidates, limit)
        lexical = await self._lexical.find(
            enterprise_id, query, limit=pool, document_ids=document_ids
        )
        vector: list[RetrievedFragment] = []
        if self._vector is not None:
            vector = await self._vector.search(
                enterprise_id, query, limit=pool, document_ids=document_ids
            )
        fused = fuse_rankings(lexical, vector, k=self._rrf_k)[:pool]
        reranked = await self._reranker.rerank(query, fused)
        return select_diverse(reranked, limit, self._max_chunks_per_document)
