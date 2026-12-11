"""HTTP tests for document listing, retrieval, deletion and processing endpoints."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_knowledge_storage
from app.core.exceptions import ConflictError
from app.knowledge.storage import KnowledgeStorage
from app.main import app
from app.models.knowledge import KnowledgeDocumentStatus
from app.services.knowledge import KnowledgeDocumentService
from tests.support import add_document_with_chunks


@pytest.fixture(autouse=True)
def override_storage(storage: KnowledgeStorage) -> None:
    """Point the API at the temporary knowledge storage for every test."""
    app.dependency_overrides[get_knowledge_storage] = lambda: storage


async def test_list_documents_returns_page_and_total(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    for index in range(3):
        await add_document_with_chunks(session_factory, "acme", f"Документ {index}", [])

    # Act
    response = await client.get(
        "/api/v1/enterprises/acme/knowledge/documents",
        params={"offset": 1, "limit": 1},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert payload["offset"] == 1
    assert payload["limit"] == 1
    assert len(payload["items"]) == 1


async def test_list_documents_rejects_invalid_pagination(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.

    # Act
    response = await client.get(
        "/api/v1/enterprises/acme/knowledge/documents",
        params={"limit": 500},
    )

    # Assert
    assert response.status_code == 422


async def test_get_document_returns_document(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "acme", "Документ", [])

    # Act
    response = await client.get(f"/api/v1/enterprises/acme/knowledge/documents/{document_id}")

    # Assert
    assert response.status_code == 200
    assert response.json()["id"] == document_id
    assert response.json()["title"] == "Документ"


async def test_process_document_schedules_without_mineru(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    called: list[tuple[int, str]] = []

    async def fake_job(document_id: int, enterprise_id: str) -> None:
        called.append((document_id, enterprise_id))

    monkeypatch.setattr("app.api.v1.endpoints.knowledge.process_document_job", fake_job)
    monkeypatch.setattr("app.api.v1.endpoints.knowledge.settings.mineru_api_url", None)

    # Act
    response = await client.post(
        f"/api/v1/enterprises/acme/knowledge/documents/{document_id}/process"
    )

    # Assert
    assert response.status_code == 202
    assert called == [(document_id, "acme")]


async def test_process_pending_schedules_uploaded_documents(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Первый",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Второй",
        [],
        status=KnowledgeDocumentStatus.PROCESSED.value,
    )
    scheduled: list[tuple[int, str]] = []

    async def fake_job(document_id: int, enterprise_id: str) -> None:
        scheduled.append((document_id, enterprise_id))

    monkeypatch.setattr("app.api.v1.endpoints.knowledge.process_document_job", fake_job)
    monkeypatch.setattr(
        "app.api.v1.endpoints.knowledge.settings.mineru_api_url",
        "http://mineru.test",
    )

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents/process-pending",
        params={"limit": 5},
    )

    # Assert
    assert response.status_code == 202
    payload = response.json()
    assert len(payload["scheduled"]) == 1
    assert payload["scheduled"][0]["status"] == "processing"
    assert len(scheduled) == 1


async def test_process_pending_skips_documents_in_conflict(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    first_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Первый",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    second_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Второй",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    original_mark_processing = KnowledgeDocumentService.mark_processing

    async def flaky_mark_processing(
        service: KnowledgeDocumentService,
        enterprise_id: str,
        document_id: int,
    ) -> object:
        if document_id == first_id:
            raise ConflictError("Document is already being processed")
        return await original_mark_processing(service, enterprise_id, document_id)

    async def fake_job(document_id: int, enterprise_id: str) -> None:
        return None

    monkeypatch.setattr(KnowledgeDocumentService, "mark_processing", flaky_mark_processing)
    monkeypatch.setattr("app.api.v1.endpoints.knowledge.process_document_job", fake_job)
    monkeypatch.setattr(
        "app.api.v1.endpoints.knowledge.settings.mineru_api_url",
        "http://mineru.test",
    )

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents/process-pending",
        params={"limit": 5},
    )

    # Assert
    assert response.status_code == 202
    scheduled = response.json()["scheduled"]
    assert [document["id"] for document in scheduled] == [second_id]


async def test_process_pending_without_mineru_returns_empty_schedule(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr("app.api.v1.endpoints.knowledge.settings.mineru_api_url", None)

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/documents/process-pending")

    # Assert
    assert response.status_code == 202
    assert response.json()["scheduled"] == []


async def test_upload_rejects_empty_document(
    client: AsyncClient,
) -> None:
    # Arrange
    files = {"file": ("empty.txt", b"", "text/plain")}

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files=files,
    )

    # Assert
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"


async def test_delete_missing_document_returns_404(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.

    # Act
    response = await client.delete("/api/v1/enterprises/acme/knowledge/documents/999")

    # Assert
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_reprocess_document_resets_and_schedules(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["старый фрагмент"],
    )
    called: list[tuple[int, str]] = []

    async def fake_job(document_id: int, enterprise_id: str) -> None:
        called.append((document_id, enterprise_id))

    monkeypatch.setattr("app.api.v1.endpoints.knowledge.process_document_job", fake_job)

    # Act
    response = await client.post(
        f"/api/v1/enterprises/acme/knowledge/documents/{document_id}/reprocess"
    )

    # Assert
    assert response.status_code == 202
    assert response.json()["status"] == "processing"
    assert response.json()["chunk_count"] == 0
    assert called == [(document_id, "acme")]


async def test_reprocess_rejects_document_in_progress(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        [],
        status=KnowledgeDocumentStatus.PROCESSING.value,
    )

    # Act
    response = await client.post(
        f"/api/v1/enterprises/acme/knowledge/documents/{document_id}/reprocess"
    )

    # Assert
    assert response.status_code == 409


async def test_upload_accepts_optional_title_less_document(
    client: AsyncClient,
) -> None:
    # Arrange
    files = {"file": ("report.md", "# Отчёт".encode(), "text/markdown")}

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files=files,
    )

    # Assert
    assert response.status_code == 201
    assert response.json()["document"]["title"] == "report"
    assert response.json()["document"]["source_filename"] == "report.md"
