"""Tests for the BM25 retrieval service and its selection limits."""

from collections.abc import Sequence

import pytest

from app.knowledge.search import BM25Index
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.services.retrieval import KnowledgeRetrievalService, RetrievedFragment


def _chunk(
    chunk_id: int,
    document_id: int,
    content: str,
    chunk_index: int = 0,
    title: str = "Документ",
) -> KnowledgeChunk:
    """Build a detached chunk with its document relationship populated."""
    document = KnowledgeDocument(
        id=document_id,
        enterprise_id="acme",
        title=title,
        source_filename=f"{document_id}.txt",
        source_path=f"external/{document_id}.txt",
        content_hash=f"hash-{document_id}",
    )
    chunk = KnowledgeChunk(
        id=chunk_id,
        document_id=document_id,
        enterprise_id="acme",
        chunk_index=chunk_index,
        page=1,
        section="Раздел",
        content=content,
    )
    chunk.document = document
    return chunk


class FakeRepository:
    """Repository double returning a pre-configured chunk sequence."""

    def __init__(self, chunks: Sequence[KnowledgeChunk]) -> None:
        self.chunks = chunks
        self.calls: list[tuple[str, Sequence[int] | None]] = []

    async def list_chunks(
        self,
        enterprise_id: str,
        document_ids: Sequence[int] | None = None,
    ) -> Sequence[KnowledgeChunk]:
        self.calls.append((enterprise_id, document_ids))
        return self.chunks


def _service(repository: FakeRepository, **kwargs: float | int) -> KnowledgeRetrievalService:
    return KnowledgeRetrievalService(repository=repository, **kwargs)  # type: ignore[arg-type]


async def test_blank_query_returns_no_fragments() -> None:
    # Arrange
    repository = FakeRepository([_chunk(1, 1, "инструкция")])
    service = _service(repository)

    # Act
    fragments = await service.search("acme", "   ")

    # Assert
    assert fragments == []
    assert repository.calls == []


async def test_empty_corpus_returns_no_fragments() -> None:
    # Arrange
    repository = FakeRepository([])
    service = _service(repository)

    # Act
    fragments = await service.search("acme", "инструкция")

    # Assert
    assert fragments == []
    assert repository.calls == [("acme", None)]


async def test_scores_are_attached_to_selected_fragments() -> None:
    # Arrange
    chunks = [
        _chunk(1, 1, "Инструкция по монтажу оборудования"),
        _chunk(2, 2, "Рецепт борща"),
    ]
    service = _service(FakeRepository(chunks))

    # Act
    fragments = await service.search("acme", "монтаж")

    # Assert
    assert len(fragments) == 1
    assert isinstance(fragments[0], RetrievedFragment)
    assert fragments[0].chunk.id == 1
    assert fragments[0].score > 0


async def test_min_score_filters_irrelevant_hits() -> None:
    # Arrange
    chunks = [_chunk(1, 1, "Инструкция по монтажу")]
    service = _service(FakeRepository(chunks), min_score=1_000_000.0)

    # Act
    fragments = await service.search("acme", "монтаж")

    # Assert
    assert fragments == []


async def test_max_chunks_per_document_keeps_context_diverse() -> None:
    # Arrange
    chunks = [
        _chunk(1, 1, "монтаж оборудования инструкция", chunk_index=0),
        _chunk(2, 1, "монтаж оборудования инструкция", chunk_index=1),
        _chunk(3, 2, "монтаж оборудования инструкция", chunk_index=0),
    ]
    service = _service(FakeRepository(chunks), max_chunks_per_document=1)

    # Act
    fragments = await service.search("acme", "монтаж")

    # Assert
    assert {fragment.chunk.document_id for fragment in fragments} == {1, 2}
    assert len(fragments) == 2


async def test_top_k_limit_stops_selection() -> None:
    # Arrange
    chunks = [_chunk(index, index, "монтаж оборудования инструкция") for index in range(1, 5)]
    service = _service(FakeRepository(chunks), max_chunks_per_document=10)

    # Act
    fragments = await service.search("acme", "монтаж", top_k=2)

    # Assert
    assert len(fragments) == 2


async def test_document_ids_are_passed_to_repository() -> None:
    # Arrange
    repository = FakeRepository([_chunk(1, 1, "монтаж оборудования")])
    service = _service(repository)

    # Act
    fragments = await service.search("acme", "монтаж", document_ids=[1, 2])

    # Assert
    assert len(fragments) == 1
    assert repository.calls == [("acme", [1, 2])]


def test_bm25_index_rejects_invalid_parameters() -> None:
    # Arrange
    contents = ["текст"]

    # Act
    with pytest.raises(ValueError):
        BM25Index(contents, k1=-1.0)
    with pytest.raises(ValueError):
        BM25Index(contents, b=1.5)

    # Assert
    # Both branches above are the check: invalid BM25 parameters are rejected.
