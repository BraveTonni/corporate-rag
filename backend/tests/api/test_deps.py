"""Tests for the dependency factories in ``app.api.deps``."""

from pathlib import Path

import pytest

from app.api import deps
from app.integrations.llm import LLMClient
from app.knowledge.storage import KnowledgeStorage
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeDocumentService
from app.services.rag import RagService
from app.services.retrieval import KnowledgeRetrievalService


def test_get_knowledge_storage_creates_layout(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Arrange
    knowledge_dir = tmp_path / "knowledge"
    monkeypatch.setattr(deps.settings, "knowledge_dir", knowledge_dir)

    # Act
    storage = deps.get_knowledge_storage()

    # Assert
    assert isinstance(storage, KnowledgeStorage)
    assert storage.external_dir.is_dir()
    assert storage.processed_dir.is_dir()


def test_get_s3_storage_returns_configured_value(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    storage = object()
    monkeypatch.setattr(deps, "get_configured_s3_storage", lambda: storage)

    # Act
    result = deps.get_s3_storage()

    # Assert
    assert result is storage


def test_get_knowledge_document_service_wires_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Arrange
    session = object()
    storage = KnowledgeStorage(tmp_path / "knowledge")
    s3 = object()

    # Act
    service = deps.get_knowledge_document_service(  # type: ignore[arg-type]
        session=session,  # type: ignore[arg-type]
        storage=storage,
        s3=s3,  # type: ignore[arg-type]
    )

    # Assert
    assert isinstance(service, KnowledgeDocumentService)
    assert service._repository._session is session  # type: ignore[attr-defined]
    assert service._session is session  # type: ignore[attr-defined]
    assert service._storage is storage  # type: ignore[attr-defined]
    assert service._s3 is s3  # type: ignore[attr-defined]


def test_get_retrieval_service_uses_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(deps.settings, "rag_top_k", 5)
    monkeypatch.setattr(deps.settings, "rag_max_chunks_per_document", 2)
    monkeypatch.setattr(deps.settings, "rag_min_score", 0.5)
    session = object()

    # Act
    service = deps.get_retrieval_service(session)  # type: ignore[arg-type]

    # Assert
    assert isinstance(service, KnowledgeRetrievalService)
    assert service._top_k == 5  # type: ignore[attr-defined]
    assert service._max_chunks_per_document == 2  # type: ignore[attr-defined]
    assert service._min_score == 0.5  # type: ignore[attr-defined]


def test_get_llm_client_builds_configured_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(deps.settings, "llm_base_url", "https://llm.test/v1")
    monkeypatch.setattr(deps.settings, "llm_api_key", "secret")
    monkeypatch.setattr(deps.settings, "llm_model", "model")
    monkeypatch.setattr(deps.settings, "llm_timeout_seconds", 12.0)
    monkeypatch.setattr(deps.settings, "llm_temperature", 0.2)
    monkeypatch.setattr(deps.settings, "llm_max_tokens", 500)

    # Act
    client = deps.get_llm_client()

    # Assert
    assert isinstance(client, LLMClient)
    assert client.is_configured is True
    assert client._base_url == "https://llm.test/v1"  # type: ignore[attr-defined]
    assert client._timeout == 12.0  # type: ignore[attr-defined]
    assert client._max_tokens == 500  # type: ignore[attr-defined]


def test_get_rag_service_uses_llm_model(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(deps.settings, "llm_model", "deepseek-chat")
    retrieval = object()

    class FakeLLM:
        async def complete(self, system_prompt: str, user_prompt: str) -> str:
            return ""

    # Act
    service = deps.get_rag_service(retrieval, FakeLLM())  # type: ignore[arg-type]

    # Assert
    assert isinstance(service, RagService)
    assert service._retrieval is retrieval  # type: ignore[attr-defined]
    assert service._model == "deepseek-chat"  # type: ignore[attr-defined]


def test_repository_is_built_for_the_request_session(tmp_path: Path) -> None:
    # Arrange
    storage = KnowledgeStorage(tmp_path / "knowledge")
    session = object()

    # Act
    service = deps.get_knowledge_document_service(  # type: ignore[arg-type]
        session=session,  # type: ignore[arg-type]
        storage=storage,
        s3=None,
    )

    # Assert
    assert isinstance(service._repository, KnowledgeRepository)  # type: ignore[attr-defined]
