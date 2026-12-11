"""Tests for the background document processing job."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import KnowledgeDocument, KnowledgeDocumentStatus
from app.services import knowledge_jobs
from app.services.knowledge_jobs import process_document_job
from tests.support import FakeMinerU, create_source_document, make_archive


@pytest.fixture
def configured_job(
    monkeypatch: pytest.MonkeyPatch,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> async_sessionmaker[AsyncSession]:
    """Configure the job module for a deterministic, isolated run."""
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_api_url", "http://mineru.test")
    monkeypatch.setattr(knowledge_jobs.settings, "knowledge_dir", storage.base_dir)
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_api_key", "secret")
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_tier", "standard")
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_timeout_seconds", 5.0)
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_poll_interval_seconds", 0.01)
    monkeypatch.setattr(knowledge_jobs, "async_session_factory", session_factory)
    monkeypatch.setattr(
        knowledge_jobs,
        "MinerUClient",
        lambda **_kwargs: FakeMinerU(archive=make_archive()),
    )
    monkeypatch.setattr(knowledge_jobs, "get_configured_s3_storage", lambda: None)
    return session_factory


async def test_job_processes_document_in_isolated_session(
    configured_job: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with configured_job() as session:
        document = await create_source_document(session, storage)

    # Act
    await process_document_job(document.id, "acme")

    # Assert
    async with configured_job() as session:
        stored = await session.get(KnowledgeDocument, document.id)
    assert stored is not None
    assert stored.status == KnowledgeDocumentStatus.PROCESSED.value
    assert stored.chunk_count >= 1


async def test_job_logs_failure_without_raising(
    configured_job: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    async with configured_job() as session:
        document = await create_source_document(session, storage, "missing.txt")
    storage.resolve_external(document.source_path).unlink()

    # Act
    await process_document_job(document.id, "acme")

    # Assert
    async with configured_job() as session:
        stored = await session.get(KnowledgeDocument, document.id)
    assert stored is not None
    assert stored.status == KnowledgeDocumentStatus.FAILED.value
    assert "Background processing failed" in caplog.text


@pytest.fixture
def job_without_mineru(
    monkeypatch: pytest.MonkeyPatch,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> async_sessionmaker[AsyncSession]:
    """Configure the job module without a MinerU endpoint."""
    monkeypatch.setattr(knowledge_jobs.settings, "mineru_api_url", None)
    monkeypatch.setattr(knowledge_jobs.settings, "knowledge_dir", storage.base_dir)
    monkeypatch.setattr(knowledge_jobs, "async_session_factory", session_factory)
    monkeypatch.setattr(knowledge_jobs, "get_configured_s3_storage", lambda: None)
    return session_factory


async def test_job_processes_text_document_without_mineru(
    job_without_mineru: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    async with job_without_mineru() as session:
        document = await create_source_document(session, storage, "notes.md")

    # Act
    await process_document_job(document.id, "acme")

    # Assert
    async with job_without_mineru() as session:
        stored = await session.get(KnowledgeDocument, document.id)
    assert stored is not None
    assert stored.status == KnowledgeDocumentStatus.PROCESSED.value
    assert stored.chunk_count >= 1


async def test_job_marks_binary_document_failed_without_mineru(
    job_without_mineru: async_sessionmaker[AsyncSession],
    storage: KnowledgeStorage,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    async with job_without_mineru() as session:
        document = await create_source_document(session, storage, "scan.pdf")

    # Act
    await process_document_job(document.id, "acme")

    # Assert
    async with job_without_mineru() as session:
        stored = await session.get(KnowledgeDocument, document.id)
    assert stored is not None
    assert stored.status == KnowledgeDocumentStatus.FAILED.value
    assert stored.error_message == (
        "MinerU is not configured: PDF and Office documents cannot be processed"
    )
    assert "Background processing failed" in caplog.text
