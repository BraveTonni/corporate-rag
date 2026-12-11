"""Smoke tests for the system endpoints."""

from httpx import AsyncClient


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
