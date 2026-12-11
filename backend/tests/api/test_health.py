"""Smoke tests for the system endpoints."""

import pytest
from httpx import AsyncClient

from app.core.config import settings


async def test_health(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


async def test_root(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    response = await client.get("/")

    # Assert
    assert response.status_code == 200
    assert response.json()["docs"] == "/docs"


async def test_health_reports_effective_reranker(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange: LLM reranking without a configured model degrades to heuristic.
    monkeypatch.setattr(settings, "rag_reranker", "llm")
    monkeypatch.setattr(settings, "llm_base_url", None)
    monkeypatch.setattr(settings, "llm_model", None)

    # Act
    response = await client.get("/health")

    # Assert
    assert response.status_code == 200
    assert response.json()["reranker"] == "heuristic"
    assert response.json()["vector_search_configured"] is True


async def test_health_reports_llm_reranker_when_configured(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(settings, "rag_reranker", "llm")
    monkeypatch.setattr(settings, "llm_base_url", "https://llm.test/v1")
    monkeypatch.setattr(settings, "llm_model", "test-model")

    # Act
    response = await client.get("/health")

    # Assert
    assert response.json()["reranker"] == "llm"
