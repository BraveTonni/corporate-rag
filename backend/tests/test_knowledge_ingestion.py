"""End-to-end tests for the MinerU ingestion service."""

import io
import json
import zipfile
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.integrations.mineru import MinerUError
from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentStatus
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeIngestionService, KnowledgeProcessingError


class FakeMinerU:
    """MinerU double returning a pre-built result archive."""

    def __init__(self, archive: bytes | None = None, error: Exception | None = None) -> None:
        self.archive = archive
        self.error = error
        self.calls: list[tuple[str, bytes]] = []

    async def parse_document(self, filename: str, content: bytes) -> bytes:
        self.calls.append((filename, content))
        if self.error is not None:
            raise self.error
        assert self.archive is not None
        return self.archive


class FakeS3:
    """In-memory object storage double for ingestion tests."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_object(self, key: str, body: bytes, content_type: str = "") -> None:
        self.objects[key] = body

    def get_object(self, key: str) -> bytes:
        return self.objects[key]


def make_archive() -> bytes:
    structured = {
        "pages": [
            {
                "page_idx": 0,
                "blocks": [
                    {"type": "title", "content": "Монтаж оборудования"},
                    {
                        "type": "text",
                        "content": "Подключите датчик к разъёму и проверьте питание.",
                    },
                ],
            }
        ]
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr(
            "structured_content.json",
            json.dumps(structured, ensure_ascii=False),
        )
        archive.writestr("markdown.md", "# Монтаж\n\nТекст")
    return buffer.getvalue()


async def create_source_document(
    session: AsyncSession,
    storage: KnowledgeStorage,
    filename: str = "manual.txt",
) -> KnowledgeDocument:
    content = b"source document"
    source_path = storage.save_source("acme", filename, content)
    document = KnowledgeDocument(
        enterprise_id="acme",
        title=Path(filename).stem,
        source_filename=filename,
        source_path=source_path,
        content_hash=f"hash-{filename}-{id(content)}",
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document


def build_service(
    session: AsyncSession,
    storage: KnowledgeStorage,
    mineru: FakeMinerU,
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
        document = await create_source_document(session, storage)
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
        document = await create_source_document(session, storage, "mirror.txt")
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
        document = await create_source_document(session, storage, "restored.txt")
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
        document = await create_source_document(session, storage, "broken.txt")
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
