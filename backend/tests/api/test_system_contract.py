"""Full response contracts for the system endpoints."""

from httpx import AsyncClient

from app.core.config import settings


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
