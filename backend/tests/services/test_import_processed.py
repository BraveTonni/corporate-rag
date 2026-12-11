"""Tests for the defensive branches of the processed-output importer."""

from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.knowledge.storage import KnowledgeStorage, source_slug
from app.repositories.knowledge import KnowledgeRepository
from app.services import knowledge as knowledge_module
from app.services.knowledge import KnowledgeDocumentService


def _service(session: AsyncSession, storage: KnowledgeStorage) -> KnowledgeDocumentService:
    return KnowledgeDocumentService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        chunk_size=400,
        chunk_overlap=40,
    )


def _with_processed(storage: KnowledgeStorage, filename: str, text: str = "# Заметка") -> None:
    external = storage.external_dir / filename
    external.parent.mkdir(parents=True, exist_ok=True)
    external.write_text(text, encoding="utf-8")
    processed = storage.processed_dir / source_slug(filename) / "mineru"
    processed.mkdir(parents=True)
    (processed / "markdown.md").write_text(text, encoding="utf-8")


async def test_import_skips_files_outside_the_flat_inbox(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    _with_processed(storage, "nested/notes.md")

    # Act
    async with session_factory() as session:
        created, skipped = await _service(session, storage).import_processed("acme")

    # Assert
    assert created == []
    assert skipped == 0


async def test_import_skips_unreadable_source(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _with_processed(storage, "broken.md")
    original = Path.read_bytes

    def flaky_read_bytes(self: Path) -> bytes:
        if self.name == "broken.md":
            raise OSError("cannot read")
        return original(self)

    monkeypatch.setattr(Path, "read_bytes", flaky_read_bytes)

    # Act
    async with session_factory() as session:
        created, skipped = await _service(session, storage).import_processed("acme")

    # Assert
    assert created == []
    assert skipped == 1


async def test_import_skips_unparseable_processed_output(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    (storage.external_dir / "empty.md").write_text("# Нет текста", encoding="utf-8")
    (storage.processed_dir / source_slug("empty.md") / "mineru").mkdir(parents=True)

    # Act
    async with session_factory() as session:
        created, skipped = await _service(session, storage).import_processed("acme")

    # Assert
    assert created == []
    assert skipped == 1


async def test_import_skips_documents_without_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _with_processed(storage, "notes.md")
    monkeypatch.setattr(
        knowledge_module,
        "chunk_blocks",
        lambda *_args, **_kwargs: [],
    )

    # Act
    async with session_factory() as session:
        created, skipped = await _service(session, storage).import_processed("acme")

    # Assert
    assert created == []
    assert skipped == 1


async def test_import_rolls_back_when_commit_fails(
    session_factory: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _with_processed(storage, "notes.md")

    async def failing_commit(_self: AsyncSession) -> None:
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(AsyncSession, "commit", failing_commit)

    # Act
    async with session_factory() as session:
        created, skipped = await _service(session, storage).import_processed("acme")

    # Assert
    assert created == []
    assert skipped == 1
