"""Full response contracts for the system endpoints."""

from httpx import AsyncClient

from app.core.config import settings
from app.knowledge.storage import ALLOWED_EXTENSIONS


async def test_health_response_contract(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    health = await client.get("/health")

    # Assert
    assert health.status_code == 200
    assert health.headers["content-type"] == "application/json"
    assert health.json() == {
        "status": "ok",
        "app": settings.app_name,
        "version": settings.app_version,
        "llm_configured": bool(settings.llm_base_url and settings.llm_model),
        "mineru_configured": bool(settings.mineru_api_url),
        "vector_search_configured": True,
        "embeddings_provider": settings.embeddings_provider,
        "reranker": settings.rag_reranker,
        "max_upload_bytes": settings.knowledge_max_upload_bytes,
        "supported_extensions": sorted(ALLOWED_EXTENSIONS),
    }


async def test_root_response_contract(client: AsyncClient) -> None:
    # Arrange: the client fixture provides an isolated application.
    # Act
    root = await client.get("/")

    # Assert
    assert root.status_code == 200
    assert root.headers["content-type"] == "application/json"
    assert root.json() == {
        "app": settings.app_name,
        "docs": "/docs",
        "health": "/health",
    }
