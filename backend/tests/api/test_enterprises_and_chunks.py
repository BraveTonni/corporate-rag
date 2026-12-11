"""HTTP tests for the enterprise directory, knowledge stats, chunks and group scope."""

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_knowledge_storage, get_llm_client
from app.knowledge.storage import KnowledgeStorage, source_slug
from app.main import app
from app.models.knowledge import KnowledgeDocumentStatus
from tests.support import FakeLLM, UnconfiguredLLM, add_document_with_chunks


@pytest.fixture(autouse=True)
def override_storage(storage: KnowledgeStorage) -> None:
    """Point the API at the temporary knowledge storage for every test."""
    app.dependency_overrides[get_knowledge_storage] = lambda: storage


async def test_enterprise_directory_aggregates_documents(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Первый", ["текст", "ещё"])
    await add_document_with_chunks(session_factory, "beta", "Второй", ["текст"])

    # Act
    response = await client.get("/api/v1/enterprises")

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert [item["id"] for item in payload["items"]] == ["acme", "beta"]
    assert payload["items"][0]["document_count"] == 1
    assert payload["items"][0]["chunk_count"] == 2
    assert payload["items"][0]["processed_documents"] == 1
    assert payload["items"][0]["last_updated_at"] is not None


async def test_enterprise_directory_is_empty_without_documents(
    client: AsyncClient,
) -> None:
    # Arrange: the isolated database has no documents.

    # Act
    response = await client.get("/api/v1/enterprises")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"items": [], "total": 0}


async def test_stats_are_scoped_and_aggregated_for_group(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Готовый", ["а", "б"])
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Загруженный",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    await add_document_with_chunks(
        session_factory,
        "beta",
        "Сломанный",
        ["в"],
        status=KnowledgeDocumentStatus.FAILED.value,
    )

    # Act
    scoped = await client.get("/api/v1/enterprises/acme/knowledge/stats")
    group = await client.get("/api/v1/enterprises/group/knowledge/stats")

    # Assert
    assert scoped.status_code == 200
    assert scoped.json() == {
        "enterprise_id": "acme",
        "documents": 2,
        "uploaded_documents": 1,
        "processing_documents": 0,
        "processed_documents": 1,
        "failed_documents": 0,
        "chunks": 2,
    }
    assert group.status_code == 200
    assert group.json()["documents"] == 3
    assert group.json()["chunks"] == 3
    assert group.json()["failed_documents"] == 1


async def test_document_chunks_are_paginated(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["первый", "второй", "третий"],
    )

    # Act
    response = await client.get(
        f"/api/v1/enterprises/acme/knowledge/documents/{document_id}/chunks",
        params={"offset": 1, "limit": 1},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 3
    assert payload["offset"] == 1
    assert payload["limit"] == 1
    assert len(payload["items"]) == 1
    assert payload["items"][0]["chunk_index"] == 1
    assert payload["document"]["id"] == document_id


async def test_document_chunks_are_isolated_by_enterprise(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "acme", "Документ", ["текст"])

    # Act
    response = await client.get(
        f"/api/v1/enterprises/beta/knowledge/documents/{document_id}/chunks"
    )

    # Assert
    assert response.status_code == 404


async def test_group_documents_span_enterprises(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Первый", ["текст"])
    await add_document_with_chunks(session_factory, "beta", "Второй", ["текст"])

    # Act
    response = await client.get("/api/v1/enterprises/group/knowledge/documents")

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 2
    assert {item["enterprise_id"] for item in payload["items"]} == {"acme", "beta"}


async def test_group_get_document_finds_any_enterprise(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "beta", "Документ", ["текст"])

    # Act
    response = await client.get(f"/api/v1/enterprises/group/knowledge/documents/{document_id}")

    # Assert
    assert response.status_code == 200
    assert response.json()["enterprise_id"] == "beta"


async def test_group_search_returns_enterprise_for_each_result(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Первый", ["монтаж оборудования"])
    await add_document_with_chunks(session_factory, "beta", "Второй", ["настройка оборудования"])

    # Act
    response = await client.post(
        "/api/v1/enterprises/group/knowledge/search",
        json={"query": "оборудование"},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["documents_used"] == 2
    assert {item["enterprise_id"] for item in payload["results"]} == {"acme", "beta"}


async def test_group_ask_reports_sources_from_different_enterprises(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Первый", ["монтаж оборудования"])
    await add_document_with_chunks(session_factory, "beta", "Второй", ["настройка оборудования"])
    app.dependency_overrides[get_llm_client] = lambda: FakeLLM("Ответ [1][2].")

    # Act
    response = await client.post(
        "/api/v1/enterprises/group/knowledge/ask",
        json={"question": "оборудование"},
    )

    # Assert
    assert response.status_code == 200
    sources = response.json()["sources"]
    assert {source["enterprise_id"] for source in sources} == {"acme", "beta"}


async def test_import_processed_registers_searchable_documents(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    (storage.external_dir / "notes.md").write_text(
        "# Заголовок\n\nТекст заметки про монтаж",
        encoding="utf-8",
    )
    processed = storage.processed_dir / source_slug("notes.md") / "mineru"
    processed.mkdir(parents=True)
    (processed / "markdown.md").write_text("# Монтаж\n\nДатчик крепится к раме.", encoding="utf-8")

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/documents/import-processed")

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert len(payload["created"]) == 1
    assert payload["created"][0]["status"] == "processed"
    assert payload["created"][0]["chunk_count"] >= 1
    search = await client.post(
        "/api/v1/enterprises/acme/knowledge/search",
        json={"query": "датчик"},
    )
    assert search.status_code == 200
    assert search.json()["total"] == 1


async def test_import_processed_skips_existing_and_missing_output(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    (storage.external_dir / "notes.md").write_text("# Заметка", encoding="utf-8")
    processed = storage.processed_dir / source_slug("notes.md") / "mineru"
    processed.mkdir(parents=True)
    (processed / "markdown.md").write_text("# Заметка", encoding="utf-8")
    (storage.external_dir / "missing.md").write_text("# Нет результата", encoding="utf-8")
    first = await client.post("/api/v1/enterprises/acme/knowledge/documents/import-processed")
    assert first.status_code == 200

    # Act
    second = await client.post("/api/v1/enterprises/acme/knowledge/documents/import-processed")

    # Assert
    assert second.status_code == 200
    assert second.json()["created"] == []
    assert second.json()["skipped"] == 2


async def test_import_processed_honours_filename_filter(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    (storage.external_dir / "notes.md").write_text("# Заметка", encoding="utf-8")
    processed = storage.processed_dir / source_slug("notes.md") / "mineru"
    processed.mkdir(parents=True)
    (processed / "markdown.md").write_text("# Заметка", encoding="utf-8")

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents/import-processed",
        json={"filenames": ["other.md"]},
    )

    # Assert
    assert response.status_code == 200
    assert response.json() == {"created": [], "skipped": 0}


async def test_ask_stream_emits_sse_frames(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Документ", ["монтаж оборудования"])
    app.dependency_overrides[get_llm_client] = lambda: FakeLLM("Монтаж описан в [1].")

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask/stream",
        json={"question": "монтаж"},
    )

    # Assert
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    body = response.text
    assert "event: phase" in body
    assert "event: sources" in body
    assert "event: token" in body
    assert "event: done" in body
    assert '"insufficient": false' in body


async def test_ask_stream_reports_domain_errors(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Документ", ["монтаж оборудования"])
    app.dependency_overrides[get_llm_client] = lambda: UnconfiguredLLM()

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask/stream",
        json={"question": "монтаж"},
    )

    # Assert
    assert response.status_code == 200
    assert "event: error" in response.text
    assert '"code": "service_unavailable"' in response.text
