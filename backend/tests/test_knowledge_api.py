"""API tests for knowledge documents, search and grounded answers."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_knowledge_storage, get_llm_client, get_s3_storage
from app.integrations.llm import LLMError, LLMTimeoutError
from app.integrations.s3 import S3StorageError
from app.knowledge.storage import KnowledgeStorage
from app.main import app
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentStatus
from app.repositories.knowledge import KnowledgeRepository

pytestmark = pytest.mark.asyncio


class FakeLLM:
    """Deterministic LLM double that records prompts."""

    is_configured = True

    def __init__(self, answer: str = "Ответ на основе документов [1].") -> None:
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.answer


class FailingLLM:
    """LLM double that fails if it is called unexpectedly."""

    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise AssertionError("LLM must not be called for an empty context")


class TimeoutLLM:
    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMTimeoutError("timeout")


class UpstreamErrorLLM:
    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMError("upstream failed")


class FakeS3:
    """Object storage double that records uploaded keys."""

    def __init__(self, error: Exception | None = None) -> None:
        self.objects: dict[str, bytes] = {}
        self.error = error

    def put_object(self, key: str, body: bytes, content_type: str = "") -> None:
        if self.error is not None:
            raise self.error
        self.objects[key] = body


@pytest.fixture
def storage(tmp_path: Path) -> KnowledgeStorage:
    knowledge_storage = KnowledgeStorage(tmp_path / "knowledge")
    knowledge_storage.ensure_layout()
    return knowledge_storage


def override_storage(knowledge_storage: KnowledgeStorage) -> None:
    app.dependency_overrides[get_knowledge_storage] = lambda: knowledge_storage


async def add_document_with_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    enterprise_id: str,
    title: str,
    contents: list[str],
    status: str = KnowledgeDocumentStatus.PROCESSED.value,
) -> int:
    async with session_factory() as session:
        document = KnowledgeDocument(
            enterprise_id=enterprise_id,
            title=title,
            source_filename=f"{title}.txt",
            source_path=f"external/{title}.txt",
            content_hash=f"hash-{enterprise_id}-{title}",
            status=status,
            chunk_count=len(contents),
        )
        session.add(document)
        await session.flush()
        for index, content in enumerate(contents):
            session.add(
                KnowledgeChunk(
                    document_id=document.id,
                    enterprise_id=enterprise_id,
                    chunk_index=index,
                    page=index + 1,
                    section="Раздел",
                    content=content,
                )
            )
        await session.commit()
        return document.id


async def test_upload_document(client: AsyncClient, storage: KnowledgeStorage) -> None:
    # Arrange
    override_storage(storage)

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files={
            "file": (
                "manual.txt",
                "Инструкция по эксплуатации".encode(),
                "text/plain",
            )
        },
        data={"title": "Руководство"},
    )

    # Assert
    assert response.status_code == 201
    document = response.json()["document"]
    assert document["title"] == "Руководство"
    assert document["status"] == "uploaded"
    assert document["enterprise_id"] == "acme"
    saved_files = [
        path for path in storage.external_dir.rglob("*") if path.name.endswith("manual.txt")
    ]
    assert len(saved_files) == 1


async def test_upload_rejects_duplicate_content(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    override_storage(storage)
    files = {"file": ("manual.txt", b"same content", "text/plain")}
    first = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files=files,
    )
    assert first.status_code == 201

    # Act
    second = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files=files,
    )

    # Assert
    assert second.status_code == 409


async def test_upload_mirrors_source_to_s3(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    override_storage(storage)
    fake_s3 = FakeS3()
    app.dependency_overrides[get_s3_storage] = lambda: fake_s3

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files={"file": ("manual.txt", b"durable content", "text/plain")},
    )

    # Assert
    assert response.status_code == 201
    assert len(fake_s3.objects) == 1
    key = next(iter(fake_s3.objects))
    assert key.startswith("external/acme/")
    assert key.endswith("manual.txt")
    assert fake_s3.objects[key] == b"durable content"


async def test_upload_reports_s3_failure(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    override_storage(storage)
    app.dependency_overrides[get_s3_storage] = lambda: FakeS3(error=S3StorageError("storage down"))

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files={"file": ("manual.txt", b"content", "text/plain")},
    )

    # Assert
    assert response.status_code == 502
    assert response.json()["code"] == "upstream_error"


async def test_sync_registers_external_files(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    override_storage(storage)
    (storage.external_dir / "notes.txt").write_text("Текст заметки", encoding="utf-8")

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/documents/sync")

    # Assert
    assert response.status_code == 200
    assert len(response.json()["created"]) == 1
    assert response.json()["skipped"] == 0


async def test_search_is_scoped_to_enterprise(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Руководство",
        ["Документ содержит инструкцию по монтажу датчика."],
    )
    await add_document_with_chunks(
        session_factory,
        "beta",
        "Секрет",
        ["Документ содержит секретную инструкцию другого предприятия."],
    )

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/search",
        json={"query": "инструкция монтаж"},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["total"] == 1
    assert payload["results"][0]["document_title"] == "Руководство"


async def test_search_returns_multiple_documents(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Первый документ",
        ["Документ описывает монтаж оборудования."],
    )
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Второй документ",
        ["Документ описывает настройку оборудования."],
    )

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/search",
        json={"query": "документ оборудование", "top_k": 5},
    )

    # Assert
    assert response.status_code == 200
    assert response.json()["documents_used"] == 2


async def test_ask_without_context_refuses_without_llm(
    client: AsyncClient,
    storage: KnowledgeStorage,
) -> None:
    # Arrange
    override_storage(storage)
    app.dependency_overrides[get_llm_client] = FailingLLM

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask",
        json={"question": "Что написано в отсутствующем документе?"},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["insufficient"] is True
    assert payload["sources"] == []
    assert "не найдено" in payload["answer"].lower()


async def test_ask_uses_several_documents(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Первый документ",
        ["Документ описывает монтаж оборудования."],
    )
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Второй документ",
        ["Документ описывает настройку оборудования."],
    )
    fake_llm = FakeLLM("Монтаж и настройка описаны в [1] и [2].")
    app.dependency_overrides[get_llm_client] = lambda: fake_llm

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask",
        json={"question": "Как установить и настроить оборудование?"},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["insufficient"] is False
    assert payload["documents_used"] == 2
    assert len(payload["sources"]) == 2
    assert len(fake_llm.calls) == 1
    assert "Фрагменты базы знаний" in fake_llm.calls[0][1]


async def test_ask_reports_insufficient_answer_from_llm(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["Документ описывает оборудование."],
    )
    app.dependency_overrides[get_llm_client] = lambda: FakeLLM("НЕДОСТАТОЧНО_ИНФОРМАЦИИ")

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask",
        json={"question": "Сколько стоит оборудование?"},
    )

    # Assert
    assert response.status_code == 200
    payload = response.json()
    assert payload["insufficient"] is True
    assert payload["sources"] == []


@pytest.mark.parametrize("llm_class", [TimeoutLLM, UpstreamErrorLLM])
async def test_ask_maps_llm_errors(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
    llm_class: type,
) -> None:
    # Arrange
    override_storage(storage)
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["Документ описывает оборудование."],
    )
    app.dependency_overrides[get_llm_client] = llm_class

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/ask",
        json={"question": "Что описано в документе?"},
    )

    # Assert
    assert response.status_code == (504 if llm_class is TimeoutLLM else 502)
    assert response.json()["code"] in {"upstream_timeout", "upstream_error"}


async def test_document_not_found_is_enterprise_scoped(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["Текст"],
    )

    # Act
    response = await client.get(f"/api/v1/enterprises/beta/knowledge/documents/{document_id}")

    # Assert
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


async def test_invalid_enterprise_id_rejected(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get("/api/v1/enterprises/!bad/knowledge/documents")

    # Assert
    assert response.status_code == 422


async def test_process_endpoint_schedules_background_job(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    override_storage(storage)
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

    monkeypatch.setattr(
        "app.api.v1.endpoints.knowledge.process_document_job",
        fake_job,
    )

    # Act
    response = await client.post(
        f"/api/v1/enterprises/acme/knowledge/documents/{document_id}/process"
    )

    # Assert
    assert response.status_code == 202
    assert called == [(document_id, "acme")]


async def test_upload_enforces_size_limit(
    client: AsyncClient,
    storage: KnowledgeStorage,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    override_storage(storage)
    monkeypatch.setattr(
        "app.api.v1.endpoints.knowledge.settings.knowledge_max_upload_bytes",
        5,
    )

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/knowledge/documents",
        files={"file": ("big.txt", b"too large", "text/plain")},
    )

    # Assert
    assert response.status_code == 413


async def test_delete_document_cascades_to_chunks(
    client: AsyncClient,
    storage: KnowledgeStorage,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    override_storage(storage)
    document_id = await add_document_with_chunks(
        session_factory,
        "acme",
        "Документ",
        ["Фрагмент, который должен исчезнуть вместе с документом."],
    )

    # Act
    response = await client.delete(f"/api/v1/enterprises/acme/knowledge/documents/{document_id}")

    # Assert
    assert response.status_code == 204
    async with session_factory() as session:
        chunks = await KnowledgeRepository(session).list_chunks("acme", [document_id])
    assert chunks == []
    get_response = await client.get(f"/api/v1/enterprises/acme/knowledge/documents/{document_id}")
    assert get_response.status_code == 404


@pytest.mark.parametrize("document_id", [2_147_483_648, 9_223_372_036_854_775_808])
async def test_document_id_out_of_range_rejected(
    client: AsyncClient,
    document_id: int,
) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get(f"/api/v1/enterprises/acme/knowledge/documents/{document_id}")

    # Assert
    assert response.status_code == 422


@pytest.fixture(autouse=True)
async def cleanup_client() -> AsyncIterator[None]:
    yield
    app.dependency_overrides.clear()
