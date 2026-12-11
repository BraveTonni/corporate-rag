"""Relevant-fragment retrieval with enterprise isolation and source diversity."""

from collections.abc import Sequence
from dataclasses import dataclass

from app.core.scope import is_group_scope
from app.knowledge.search import BM25Index
from app.models.knowledge import KnowledgeChunk
from app.repositories.knowledge import KnowledgeRepository


@dataclass(frozen=True)
class RetrievedFragment:
    """A chunk selected for the answer context."""

    chunk: KnowledgeChunk
    score: float


class KnowledgeRetrievalService:
    """Rank chunks of one enterprise and keep several documents in the context."""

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

    async def search(
        self,
        enterprise_id: str,
        query: str,
        top_k: int | None = None,
        document_ids: Sequence[int] | None = None,
    ) -> list[RetrievedFragment]:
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
        hits = index.search(query)
        limit = top_k or self._top_k
        per_document: dict[int, int] = {}
        selected: list[RetrievedFragment] = []

        for hit in hits:
            if hit.score < self._min_score:
                continue
            chunk = chunks[hit.index]
            document_id = chunk.document_id
            if per_document.get(document_id, 0) >= self._max_chunks_per_document:
                continue
            per_document[document_id] = per_document.get(document_id, 0) + 1
            selected.append(RetrievedFragment(chunk=chunk, score=float(hit.score)))
            if len(selected) >= limit:
                break

        return selected
