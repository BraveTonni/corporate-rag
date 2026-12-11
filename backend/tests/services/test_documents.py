"""Tests for the knowledge document lifecycle service."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UpstreamServiceError,
)
from app.integrations.s3 import S3StorageError
from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentStatus
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeDocumentService
from tests.support import FakeS3


def _service(
    session: AsyncSession,
    storage: KnowledgeStorage,
    s3: FakeS3 | None = None,
) -> KnowledgeDocumentService:
    return KnowledgeDocumentService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        s3=s3,  # type: ignore[arg-type]
    )


async def test_create_from_upload_persists_document_and_source(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        document = await service.create_from_upload(
            "acme",
            "nested/manual.PDF",
            b"%PDF-1.7",
            title="Руководство",
        )

        # Assert
        assert document.id is not None
        assert document.title == "Руководство"
        assert document.source_filename == "manual.PDF"
        assert document.status == KnowledgeDocumentStatus.UPLOADED.value
        assert storage.resolve_external(document.source_path).read_bytes() == b"%PDF-1.7"


async def test_create_from_upload_defaults_title_to_filename_stem(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        document = await service.create_from_upload("acme", "notes.txt", b"text")

    # Assert
    assert document.title == "notes"


async def test_create_from_upload_rejects_empty_content(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        with pytest.raises(BadRequestError, match="empty"):
            await service.create_from_upload("acme", "manual.txt", b"")

    # Assert
    # An empty upload must be rejected before anything is persisted.


async def test_create_from_upload_maps_unsupported_filename_to_bad_request(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        with pytest.raises(BadRequestError):
            await service.create_from_upload("acme", "malware.exe", b"binary")

    # Assert
    # The storage validation error must be translated into a 400-level error.


async def test_create_from_upload_rejects_duplicate_content(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)
        await service.create_from_upload("acme", "manual.txt", b"same")

        # Act
        with pytest.raises(ConflictError):
            await service.create_from_upload("acme", "copy.txt", b"same")

    # Assert
    # The same content cannot be indexed twice for one enterprise.


async def test_create_from_upload_reports_s3_failure(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage, FakeS3(error=S3StorageError("down")))

        # Act
        with pytest.raises(UpstreamServiceError, match="Object storage"):
            await service.create_from_upload("acme", "manual.txt", b"content")

    # Assert
    # A failing durable mirror must surface as a structured upstream error.


async def test_sync_skips_nested_files_and_duplicates(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    nested = storage.external_dir / "nested"
    nested.mkdir()
    (nested / "deep.txt").write_text("deep", encoding="utf-8")
    (storage.external_dir / "flat.txt").write_text("flat", encoding="utf-8")
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        created, skipped = await service.sync_from_external("acme")
        again_created, again_skipped = await service.sync_from_external("acme")

    # Assert
    assert [document.source_filename for document in created] == ["flat.txt"]
    assert skipped == 0
    assert again_created == []
    assert again_skipped == 1


async def test_sync_skips_unreadable_files(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    (storage.external_dir / "broken.txt").write_text("text", encoding="utf-8")

    def raising_read_bytes(self: Path) -> bytes:
        raise OSError("cannot read")

    monkeypatch.setattr(Path, "read_bytes", raising_read_bytes)
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        created, skipped = await service.sync_from_external("acme")

    # Assert
    assert created == []
    assert skipped == 1


async def test_sync_mirrors_sources_to_s3(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    (storage.external_dir / "flat.txt").write_text("flat", encoding="utf-8")
    fake_s3 = FakeS3()
    async with session_factory() as session:
        service = _service(session, storage, fake_s3)

        # Act
        created, skipped = await service.sync_from_external("acme")

    # Assert
    assert len(created) == 1
    assert skipped == 0
    key = next(iter(fake_s3.objects))
    assert key == "external/flat.txt"
    assert fake_s3.objects[key] == b"flat"
    assert fake_s3.content_types[key] == "text/plain"


async def test_sync_logs_s3_failure_and_keeps_local_document(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    (storage.external_dir / "flat.txt").write_text("flat", encoding="utf-8")
    async with session_factory() as session:
        service = _service(session, storage, FakeS3(error=S3StorageError("down")))

        # Act
        created, skipped = await service.sync_from_external("acme")

    # Assert
    assert len(created) == 1
    assert skipped == 0
    assert "Could not mirror" in caplog.text


async def test_sync_skips_documents_that_fail_to_commit(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    (storage.external_dir / "flat.txt").write_text("flat", encoding="utf-8")
    async with session_factory() as session:
        service = _service(session, storage)

        async def failing_commit() -> None:
            raise RuntimeError("database is down")

        monkeypatch.setattr(session, "commit", failing_commit)

        # Act
        created, skipped = await service.sync_from_external("acme")

    # Assert
    assert created == []
    assert skipped == 1


async def test_list_get_and_pending_documents(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)
        uploaded = await service.create_from_upload("acme", "first.txt", b"first")
        await service.create_from_upload("acme", "second.txt", b"second")

        # Act
        documents, total = await service.list_documents("acme", offset=0, limit=10)
        fetched = await service.get_document("acme", uploaded.id)
        pending = await service.list_pending("acme", limit=1)

    # Assert
    assert total == 2
    assert len(documents) == 2
    assert fetched.id == uploaded.id
    assert [document.id for document in pending] == [uploaded.id]


async def test_get_document_raises_not_found(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)

        # Act
        with pytest.raises(NotFoundError, match="id=42"):
            await service.get_document("acme", 42)

    # Assert
    # A missing document must be reported as a structured 404.


async def test_mark_processing_rejects_processing_and_processed_documents(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with session_factory() as session:
        service = _service(session, storage)
        document = await service.create_from_upload("acme", "manual.txt", b"content")

        # Act
        marked = await service.mark_processing("acme", document.id)
        marked_status = marked.status
        with pytest.raises(ConflictError, match="already being processed"):
            await service.mark_processing("acme", document.id)

        stored = await session.get(KnowledgeDocument, document.id)
        assert stored is not None
        stored.status = KnowledgeDocumentStatus.PROCESSED.value
        await session.commit()
        with pytest.raises(ConflictError, match="already processed"):
            await service.mark_processing("acme", document.id)

    # Assert
    assert marked_status == KnowledgeDocumentStatus.PROCESSING.value


async def test_delete_document_removes_rows_and_artifacts(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    fake_s3 = FakeS3()
    async with session_factory() as session:
        service = _service(session, storage, fake_s3)
        document = await service.create_from_upload("acme", "manual.txt", b"content")
        storage.extract_zip(document.id, _empty_zip_with_file())

        # Act
        await service.delete_document("acme", document.id)

        # Assert
        assert await session.get(KnowledgeDocument, document.id) is None
        assert not storage.processed_dir_for(document.id).exists()
        assert fake_s3.deleted_prefixes == [f"processed/{document.id}/"]


async def test_delete_document_survives_storage_and_s3_failures(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    async with session_factory() as session:
        document = await _service(session, storage).create_from_upload(
            "acme",
            "manual.txt",
            b"content",
        )
        service = _service(session, storage, FakeS3(delete_error=S3StorageError("down")))

        def failing_delete(_document_id: int) -> None:
            raise OSError("locked")

        service._storage.delete_processed = failing_delete  # type: ignore[method-assign]

        # Act
        await service.delete_document("acme", document.id)

    # Assert
    assert await session.get(KnowledgeDocument, document.id) is None
    assert "Could not delete processed files" in caplog.text
    assert "Could not delete object storage artifacts" in caplog.text


def _empty_zip_with_file() -> bytes:
    """Return a minimal valid ZIP archive with one text member."""
    import io
    import zipfile

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("markdown.md", "# Document")
    return buffer.getvalue()
