"""Tests for the knowledge service vector-index hooks and rebuild path."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import ConflictError, UpstreamServiceError
from app.integrations.embeddings import EmbeddingError
from app.integrations.qdrant import QdrantError
from app.knowledge.storage import KnowledgeStorage, source_slug
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import (
    KnowledgeDocumentService,
    index_chunks_safely,
)


class FakeVectorIndex:
    """Vector index double recording calls and optionally failing."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.indexed: list[int] = []
        self.deleted: list[int] = []

    @property
    def collection(self) -> str:
        return "knowledge_chunks"

    async def index_chunks(self, chunks) -> int:  # type: ignore[no-untyped-def]
        self.indexed.extend(chunk.id for chunk in chunks)
        if self.error is not None:
            raise self.error
        return len(chunks)

    async def delete_document(self, document_id: int) -> None:
        self.deleted.append(document_id)
        if self.error is not None:
            raise self.error


def _service(
    session: AsyncSession,
    storage: KnowledgeStorage,
    vector_index: FakeVectorIndex | None,
) -> KnowledgeDocumentService:
    return KnowledgeDocumentService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        vector_index=vector_index,  # type: ignore[arg-type]
    )


async def test_index_chunks_safely_noops_without_index() -> None:
    # Act / Assert: must not raise when vector search is disabled.
    await index_chunks_safely(None, [])


async def test_index_chunks_safely_swallows_backend_errors() -> None:
    # Act / Assert
    await index_chunks_safely(FakeVectorIndex(EmbeddingError("boom")), [])  # type: ignore[arg-type]
    await index_chunks_safely(FakeVectorIndex(QdrantError("boom")), [])  # type: ignore[arg-type]


async def test_rebuild_vector_index_requires_enabled_search(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, KnowledgeStorage(tmp_path / "knowledge"), None)

        # Act / Assert
        with pytest.raises(ConflictError, match="Vector search is disabled"):
            await service.rebuild_vector_index("acme")


async def test_rebuild_vector_index_indexes_scope_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    vector_index = FakeVectorIndex()
    async with session_factory() as session:
        session.add(
            KnowledgeDocument(
                enterprise_id="acme",
                title="Документ",
                source_filename="doc.txt",
                source_path="external/doc.txt",
                content_hash="hash-1",
            )
        )
        await session.commit()
        session.add_all(
            [
                KnowledgeChunk(
                    enterprise_id="acme",
                    document_id=1,
                    chunk_index=0,
                    page=1,
                    section="Раздел",
                    content="Монтаж оборудования",
                ),
                KnowledgeChunk(
                    enterprise_id="other",
                    document_id=2,
                    chunk_index=0,
                    page=1,
                    section="Раздел",
                    content="Чужой фрагмент",
                ),
            ]
        )
        await session.commit()
        service = _service(
            session,
            KnowledgeStorage(tmp_path / "knowledge"),
            vector_index,
        )

        # Act
        indexed, collection = await service.rebuild_vector_index("acme")

        # Assert: only the enterprise scope reaches the index.
        assert (indexed, collection) == (1, "knowledge_chunks")
        assert vector_index.indexed == [1]


async def test_rebuild_vector_index_wraps_backend_errors(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(
            session,
            KnowledgeStorage(tmp_path / "knowledge"),
            FakeVectorIndex(QdrantError("boom")),
        )

        # Act / Assert
        with pytest.raises(UpstreamServiceError, match="rebuild failed"):
            await service.rebuild_vector_index("acme")


async def test_import_processed_indexes_created_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange: pre-computed MinerU output on disk.
    external = storage.external_dir / "doc.txt"
    external.parent.mkdir(parents=True, exist_ok=True)
    external.write_text("# Титул\n\nМонтаж оборудования по инструкции", encoding="utf-8")
    processed = storage.processed_dir / source_slug("doc.txt") / "mineru"
    processed.mkdir(parents=True)
    (processed / "markdown.md").write_text(
        "# Титул\n\nМонтаж оборудования по инструкции", encoding="utf-8"
    )

    vector_index = FakeVectorIndex()
    async with session_factory() as session:
        service = _service(session, storage, vector_index)

        # Act
        created, skipped = await service.import_processed("acme")

        # Assert
        assert len(created) == 1
        assert skipped == 0
        assert len(vector_index.indexed) == 1


async def test_delete_document_removes_vectors(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    vector_index = FakeVectorIndex()
    async with session_factory() as session:
        session.add(
            KnowledgeDocument(
                enterprise_id="acme",
                title="Документ",
                source_filename="doc.txt",
                source_path="external/doc.txt",
                content_hash="hash-1",
            )
        )
        await session.commit()
        service = _service(
            session,
            KnowledgeStorage(tmp_path / "knowledge"),
            vector_index,
        )

        # Act
        await service.delete_document("acme", 1)

        # Assert
        assert vector_index.deleted == [1]
