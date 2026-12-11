"""Tests for the hybrid retrieval pipeline: fusion, vector stage, reranking."""

from collections.abc import Sequence

import pytest

from app.integrations.embeddings import EmbeddingError
from app.integrations.qdrant import QdrantError, QdrantHit
from app.models.knowledge import KnowledgeChunk
from app.services.retrieval import (
    HybridRetrievalService,
    KnowledgeRetrievalService,
    RetrievedFragment,
    VectorSearchStage,
    fuse_rankings,
    select_diverse,
)


def _chunk(
    chunk_id: int,
    document_id: int,
    content: str,
    enterprise_id: str = "acme",
) -> KnowledgeChunk:
    return KnowledgeChunk(
        id=chunk_id,
        document_id=document_id,
        enterprise_id=enterprise_id,
        chunk_index=chunk_id,
        page=1,
        section="Раздел",
        content=content,
    )


def _fragment(chunk_id: int, document_id: int, content: str) -> RetrievedFragment:
    return RetrievedFragment(chunk=_chunk(chunk_id, document_id, content), score=1.0)


class FakeEmbedder:
    """Embedder double producing a fixed vector."""

    dim = 4

    async def embed(self, texts: list[str]) -> list[list[float]]:
        return [[0.1] * 4 for _ in texts]


class FakeQdrant:
    """Qdrant double serving canned hits."""

    def __init__(self, hits: list[tuple[int, float]] | None = None) -> None:
        self._hits = hits or []

    async def search(
        self,
        vector: list[float],
        limit: int,
        enterprise_ids: list[str] | None = None,
        document_ids: list[int] | None = None,
    ) -> list[QdrantHit]:
        return [
            QdrantHit(id=point_id, score=score, payload={"chunk_id": point_id})
            for point_id, score in self._hits
        ]


class FakeRepository:
    """Repository double serving a fixed chunk set."""

    def __init__(self, chunks: Sequence[KnowledgeChunk]) -> None:
        self.chunks = list(chunks)

    async def list_chunks(
        self,
        enterprise_id: str | None,
        document_ids: Sequence[int] | None = None,
    ) -> Sequence[KnowledgeChunk]:
        return [
            chunk
            for chunk in self.chunks
            if chunk.enterprise_id == enterprise_id or enterprise_id is None
        ]

    async def get_chunks_by_ids(self, chunk_ids: Sequence[int]) -> Sequence[KnowledgeChunk]:
        return [chunk for chunk in self.chunks if chunk.id in chunk_ids]


class NoopLikeReranker:
    """Identity reranker for pipeline tests."""

    async def rerank(
        self, query: str, fragments: list[RetrievedFragment]
    ) -> list[RetrievedFragment]:
        return list(fragments)


def test_fuse_rankings_merges_by_reciprocal_rank() -> None:
    # Arrange
    first = [_fragment(1, 1, "a"), _fragment(2, 1, "b")]
    second = [_fragment(2, 1, "b"), _fragment(3, 2, "c")]

    # Act
    fused = fuse_rankings(first, second, k=1)

    # Assert: chunk 2 appears in both rankings (1/(1+2) + 1/(1+1)) and wins.
    scores = {fragment.chunk.id: fragment.score for fragment in fused}
    assert scores[2] == pytest.approx(1 / 3 + 1 / 2)
    assert scores[1] == pytest.approx(1 / 2)
    assert scores[3] == pytest.approx(1 / 3)
    assert fused[0].chunk.id == 2


def test_fuse_rankings_single_ranking_preserves_order() -> None:
    # Arrange
    ranking = [_fragment(1, 1, "a"), _fragment(2, 1, "b")]

    # Act
    fused = fuse_rankings(ranking)

    # Assert: rank 1 earns a strictly higher fused score than rank 2.
    assert [fragment.chunk.id for fragment in fused] == [1, 2]
    assert fused[0].score > fused[1].score


def test_fuse_rankings_ties_keep_first_seen_order() -> None:
    # Arrange: two disjoint rankings produce equal fused scores.
    first = [_fragment(1, 1, "a")]
    second = [_fragment(2, 1, "b")]

    # Act
    fused = fuse_rankings(first, second, k=60)

    # Assert: both get 1/(60+1); the earliest seen comes first.
    assert [fragment.chunk.id for fragment in fused] == [1, 2]


def test_select_diverse_caps_per_document_and_respects_limit() -> None:
    # Arrange
    fragments = [
        RetrievedFragment(chunk=_chunk(1, 1, "a"), score=5.0),
        RetrievedFragment(chunk=_chunk(2, 1, "b"), score=4.0),
        RetrievedFragment(chunk=_chunk(3, 2, "c"), score=3.0),
        RetrievedFragment(chunk=_chunk(4, 2, "d"), score=2.0),
    ]

    # Act
    selected = select_diverse(fragments, limit=3, max_per_document=1)

    # Assert: at most one chunk per document, in score order.
    assert [fragment.chunk.id for fragment in selected] == [1, 3]


async def test_lexical_find_applies_min_score_and_limit() -> None:
    # Arrange
    chunks = [_chunk(1, 1, "Монтаж оборудования по инструкции")]
    service = KnowledgeRetrievalService(
        repository=FakeRepository(chunks),  # type: ignore[arg-type]
        min_score=0.01,
    )

    # Act
    hits = await service.find("acme", "монтаж оборудования", limit=5)
    none = await service.find("acme", "   ")

    # Assert
    assert [fragment.chunk.id for fragment in hits] == [1]
    assert none == []


async def test_vector_search_stage_returns_fragments_in_hit_order() -> None:
    # Arrange
    chunks = [_chunk(2, 1, "b"), _chunk(3, 1, "c")]
    stage = VectorSearchStage(
        FakeQdrant([(2, 0.9), (3, 0.5)]),  # type: ignore[arg-type]
        FakeEmbedder(),  # type: ignore[arg-type]
        FakeRepository(chunks),  # type: ignore[arg-type]
    )

    # Act
    fragments = await stage.search("acme", "вопрос", limit=2)

    # Assert
    assert [fragment.chunk.id for fragment in fragments] == [2, 3]


async def test_vector_search_stage_skips_stale_point_ids() -> None:
    # Arrange
    stage = VectorSearchStage(
        FakeQdrant([(99, 0.9), (2, 0.5)]),  # type: ignore[arg-type]
        FakeEmbedder(),  # type: ignore[arg-type]
        FakeRepository([_chunk(2, 1, "b")]),  # type: ignore[arg-type]
    )

    # Act
    fragments = await stage.search("acme", "вопрос", limit=2)

    # Assert
    assert [fragment.chunk.id for fragment in fragments] == [2]


async def test_vector_search_stage_degrades_on_backend_errors() -> None:
    # Arrange
    class FailingEmbedder:
        dim = 4

        async def embed(self, texts: list[str]) -> list[list[float]]:
            raise EmbeddingError("boom")

    class FailingQdrant:
        async def search(
            self,
            vector: list[float],
            limit: int,
            enterprise_ids: list[str] | None = None,
            document_ids: list[int] | None = None,
        ) -> list[QdrantHit]:
            raise QdrantError("boom")

    repository: FakeRepository = FakeRepository([])
    embedding_stage = VectorSearchStage(
        FakeQdrant(),  # type: ignore[arg-type]
        FailingEmbedder(),  # type: ignore[arg-type]
        repository,  # type: ignore[arg-type]
    )
    qdrant_stage = VectorSearchStage(
        FailingQdrant(),  # type: ignore[arg-type]
        FakeEmbedder(),  # type: ignore[arg-type]
        repository,  # type: ignore[arg-type]
    )

    # Act / Assert: both failure kinds degrade to an empty vector ranking.
    assert await embedding_stage.search("acme", "вопрос", limit=5) == []
    assert await qdrant_stage.search("acme", "вопрос", limit=5) == []


async def test_hybrid_service_fuses_and_applies_diversity() -> None:
    # Arrange
    chunks = [
        _chunk(1, 1, "Монтаж оборудования выполняется по инструкции"),
        _chunk(2, 1, "Монтаж оборудования требует инструментов"),
        _chunk(3, 2, "Монтаж оборудования завершается проверкой"),
    ]
    lexical = KnowledgeRetrievalService(repository=FakeRepository(chunks))  # type: ignore[arg-type]
    service = HybridRetrievalService(
        lexical=lexical,
        reranker=NoopLikeReranker(),
        vector=VectorSearchStage(
            FakeQdrant([(3, 0.99), (2, 0.4)]),  # type: ignore[arg-type]
            FakeEmbedder(),  # type: ignore[arg-type]
            FakeRepository(chunks),  # type: ignore[arg-type]
        ),
        top_k=2,
        max_chunks_per_document=1,
        candidates=10,
    )

    # Act
    fragments = await service.search("acme", "монтаж оборудования")

    # Assert: chunk 3 leads (top vector hit fused with lexical), diversity caps
    # document 1 at one chunk — chunk 2 outranks chunk 1 via its vector hit.
    assert [fragment.chunk.id for fragment in fragments] == [3, 2]


async def test_hybrid_service_works_without_vector_stage() -> None:
    # Arrange
    chunks = [_chunk(1, 1, "Монтаж оборудования выполняется по инструкции")]
    service = HybridRetrievalService(
        lexical=KnowledgeRetrievalService(repository=FakeRepository(chunks)),  # type: ignore[arg-type]
        reranker=NoopLikeReranker(),
        vector=None,
    )

    # Act
    fragments = await service.search("acme", "монтаж оборудования")

    # Assert
    assert [fragment.chunk.id for fragment in fragments] == [1]
    assert await service.search("acme", "   ") == []


async def test_hybrid_service_passes_document_ids_to_stages() -> None:
    # Arrange
    chunks = [_chunk(1, 1, "Монтаж оборудования по инструкции")]
    lexical = KnowledgeRetrievalService(repository=FakeRepository(chunks))  # type: ignore[arg-type]
    service = HybridRetrievalService(
        lexical=lexical,
        reranker=NoopLikeReranker(),
        vector=None,
    )

    # Act
    fragments = await service.search("acme", "монтаж", document_ids=[1])

    # Assert
    assert [fragment.chunk.id for fragment in fragments] == [1]


async def test_vector_search_stage_returns_empty_for_zero_hits() -> None:
    # Arrange
    stage = VectorSearchStage(
        FakeQdrant(),  # type: ignore[arg-type]
        FakeEmbedder(),  # type: ignore[arg-type]
        FakeRepository([_chunk(2, 1, "b")]),  # type: ignore[arg-type]
    )

    # Act
    fragments = await stage.search("acme", "вопрос", limit=3)

    # Assert
    assert fragments == []
