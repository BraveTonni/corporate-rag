"""Tests for the MinerU ingestion service and its transaction handling."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import NotFoundError
from app.integrations.mineru import MinerUError
from app.integrations.s3 import S3StorageError
from app.knowledge.storage import KnowledgeStorage, source_slug
from app.models.knowledge import KnowledgeDocumentStatus
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeIngestionService, KnowledgeProcessingError
from tests.support import FakeMinerU, FakeS3, create_source_document, make_archive


def build_service(
    session: AsyncSession,
    storage: KnowledgeStorage,
    mineru: FakeMinerU | None,
    s3: FakeS3 | None = None,
) -> KnowledgeIngestionService:
    return KnowledgeIngestionService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        mineru_client=mineru,  # type: ignore[arg-type]
        chunk_size=400,
        chunk_overlap=40,
        s3=s3,  # type: ignore[arg-type]
    )


async def test_process_document_creates_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "manual.pdf")
        mineru = FakeMinerU(archive=make_archive())
        service = build_service(session, storage, mineru)

        # Act
        processed = await service.process_document("acme", document.id)

        # Assert
        assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
        assert processed.chunk_count >= 1
        assert processed.processed_path
        assert document.id == processed.id
        assert len(mineru.calls) == 1

        chunks = await KnowledgeRepository(session).list_chunks("acme", [document.id])
        assert chunks
        assert "Подключите датчик" in " ".join(chunk.content for chunk in chunks)
        structured_path = (
            storage.processed_dir_for(document.id) / "mineru" / "structured_content.json"
        )
        assert structured_path.is_file()


async def test_process_document_mirrors_archive_to_s3(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "mirror.pdf")
        fake_s3 = FakeS3()
        archive = make_archive()
        service = build_service(
            session,
            storage,
            FakeMinerU(archive=archive),
            s3=fake_s3,
        )

        # Act
        processed = await service.process_document("acme", document.id)

        # Assert
        assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
        archive_key = f"processed/{document.id}/mineru.zip"
        assert fake_s3.objects[archive_key] == archive


async def test_process_document_restores_missing_source_from_s3(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "restored.pdf")
        source_path = storage.resolve_external(document.source_path)
        fake_s3 = FakeS3()
        fake_s3.objects[document.source_path] = source_path.read_bytes()
        source_path.unlink()
        service = build_service(
            session,
            storage,
            FakeMinerU(archive=make_archive()),
            s3=fake_s3,
        )

        # Act
        processed = await service.process_document("acme", document.id)

        # Assert
        assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
        assert source_path.is_file()


async def test_process_failure_marks_document_failed(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "broken.pdf")
        service = build_service(
            session,
            storage,
            FakeMinerU(error=MinerUError("MinerU is unavailable")),
        )

        # Act
        with pytest.raises(KnowledgeProcessingError, match="MinerU is unavailable"):
            await service.process_document("acme", document.id)

        # Assert
        await session.refresh(document)
        assert document.status == KnowledgeDocumentStatus.FAILED.value
        assert document.error_message == "MinerU is unavailable"
        assert document.chunk_count == 0
        assert not (storage.processed_dir_for(document.id)).exists()


async def test_process_document_rejects_missing_document(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        service = build_service(session, storage, FakeMinerU(archive=make_archive()))

        # Act
        with pytest.raises(NotFoundError, match="id=999"):
            await service.process_document("acme", 999)

    # Assert
    # A stale background task must not crash on a deleted document.


async def test_process_document_skips_already_processed_document(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "done.pdf")
        document.status = KnowledgeDocumentStatus.PROCESSED.value
        await session.commit()
        mineru = FakeMinerU(archive=make_archive())
        service = build_service(session, storage, mineru)

        # Act
        processed = await service.process_document("acme", document.id)

    # Assert
    assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
    assert mineru.calls == []


async def test_process_document_ignores_s3_archive_failure(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "mirror-fail.pdf")
        service = build_service(
            session,
            storage,
            FakeMinerU(archive=make_archive()),
            s3=FailingPutS3(),
        )

        # Act
        processed = await service.process_document("acme", document.id)

    # Assert
    assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
    assert "Could not mirror processed archive" in caplog.text


async def test_process_document_reports_generic_failure_message(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "invalid.pdf")
        service = build_service(session, storage, FakeMinerU(archive=b"not a zip archive"))

        # Act
        with pytest.raises(KnowledgeProcessingError, match="Не удалось обработать документ"):
            await service.process_document("acme", document.id)

        # Assert
        await session.refresh(document)
        assert document.status == KnowledgeDocumentStatus.FAILED.value
        assert document.error_message == "Не удалось обработать документ"


class FailingPutS3(FakeS3):
    """Object storage double whose archive uploads fail."""

    def put_object(self, key: str, body: bytes, content_type: str = "") -> None:
        raise S3StorageError("storage is down")


async def test_process_text_document_without_mineru(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "notes.md")
        service = build_service(session, storage, None)

        # Act
        processed = await service.process_document("acme", document.id)

        # Assert
        assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
        assert processed.chunk_count >= 1
        assert processed.processed_path is None
        chunks = await KnowledgeRepository(session).list_chunks("acme", [document.id])
        assert "source document" in " ".join(chunk.content for chunk in chunks)


async def test_process_binary_document_without_mineru_marks_failed(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    async with session_factory() as session:
        document = await create_source_document(session, storage, "scan.pdf")
        service = build_service(session, storage, None)

        # Act
        with pytest.raises(KnowledgeProcessingError, match="MinerU is not configured"):
            await service.process_document("acme", document.id)

        # Assert
        await session.refresh(document)
        assert document.status == KnowledgeDocumentStatus.FAILED.value
        assert document.error_message == (
            "MinerU is not configured: PDF and Office documents cannot be processed"
        )


async def test_process_binary_document_reuses_precomputed_output(
    session_factory: async_sessionmaker[AsyncSession],
    tmp_path: Path,
) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    preprocessed = storage.processed_dir / source_slug("scan.pdf") / "mineru"
    preprocessed.mkdir(parents=True)
    (preprocessed / "markdown.md").write_text("# Монтаж\n\nТекст из MinerU", encoding="utf-8")
    async with session_factory() as session:
        document = await create_source_document(session, storage, "scan.pdf")
        service = build_service(session, storage, None)

        # Act
        processed = await service.process_document("acme", document.id)

        # Assert
        assert processed.status == KnowledgeDocumentStatus.PROCESSED.value
        assert processed.chunk_count >= 1
        assert processed.processed_path is not None
        chunks = await KnowledgeRepository(session).list_chunks("acme", [document.id])
        assert "Текст из MinerU" in " ".join(chunk.content for chunk in chunks)

