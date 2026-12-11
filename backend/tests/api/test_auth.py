"""Authentication behavior for the versioned API."""

from httpx import AsyncClient
from pytest import MonkeyPatch

from app.core.config import settings


async def test_v1_endpoints_are_open_without_configured_api_key(
    client: AsyncClient,
    monkeypatch: MonkeyPatch,
) -> None:
    # Arrange: authentication is disabled while API_KEY is unset.
    monkeypatch.setattr(settings, "api_key", None)

    # Act
    response = await client.get("/api/v1/enterprises")

    # Assert
    assert response.status_code == 200


async def test_v1_endpoints_reject_missing_api_key(
    client: AsyncClient,
    monkeypatch: MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(settings, "api_key", "secret-value")

    # Act
    response = await client.get("/api/v1/enterprises")

    # Assert
    assert response.status_code == 401
    assert response.json()["detail"] == "Missing or invalid API key"


async def test_v1_endpoints_reject_wrong_api_key(
    client: AsyncClient,
    monkeypatch: MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(settings, "api_key", "secret-value")

    # Act
    response = await client.get(
        "/api/v1/enterprises",
        headers={"X-API-Key": "not-the-secret"},
    )

    # Assert
    assert response.status_code == 401


async def test_v1_endpoints_accept_valid_api_key(
    client: AsyncClient,
    monkeypatch: MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(settings, "api_key", "secret-value")

    # Act
    response = await client.get(
        "/api/v1/enterprises",
        headers={"X-API-Key": "secret-value"},
    )

    # Assert
    assert response.status_code == 200
