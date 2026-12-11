"""Tests for the embedding backends using ``httpx.MockTransport``."""

import math

import httpx
import pytest

from app.integrations.embeddings import (
    ApiEmbedder,
    EmbeddingError,
    EmbeddingResponseError,
    EmbeddingTimeoutError,
    HashingEmbedder,
    _normalize,
)


def _api_embedder(handler) -> ApiEmbedder:
    return ApiEmbedder(
        base_url="https://embeddings.test/v1",
        api_key="secret",
        model="embed-model",
        transport=httpx.MockTransport(handler),
    )


def _embeddings_response(vectors: list[list[float]]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"data": [{"embedding": vector} for vector in vectors]},
    )


async def test_api_embedder_returns_unit_vectors_in_order() -> None:
    # Arrange
    captured: dict[object, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["payload"] = request.read()
        captured["auth"] = request.headers.get("Authorization")
        return _embeddings_response([[3.0, 4.0], [0.0, 0.0]])

    embedder = _api_embedder(handler)

    # Act
    vectors = await embedder.embed(["первый текст", "второй"])

    # Assert
    assert math.isclose(sum(value * value for value in vectors[0]), 1.0)
    assert vectors[1] == [0.0, 0.0]
    assert captured["auth"] == "Bearer secret"
    assert b"embed-model" in captured["payload"]  # type: ignore[operator]


async def test_api_embedder_empty_batch_skips_request() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("no request expected")

    embedder = _api_embedder(handler)

    # Act
    vectors = await embedder.embed([])

    # Assert
    assert vectors == []


async def test_api_embedder_maps_timeout_to_domain_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("too slow")

    embedder = _api_embedder(handler)

    # Act / Assert
    with pytest.raises(EmbeddingTimeoutError):
        await embedder.embed(["text"])


async def test_api_embedder_maps_transport_error_to_domain_error() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    embedder = _api_embedder(handler)

    # Act / Assert
    with pytest.raises(EmbeddingError):
        await embedder.embed(["text"])


async def test_api_embedder_non_success_raises_response_error() -> None:
    # Arrange
    embedder = _api_embedder(lambda request: httpx.Response(503))

    # Act / Assert
    with pytest.raises(EmbeddingResponseError, match="503"):
        await embedder.embed(["text"])


async def test_api_embedder_malformed_payload_raises_response_error() -> None:
    # Arrange
    embedder = _api_embedder(lambda request: httpx.Response(200, json={"nope": []}))

    # Act / Assert
    with pytest.raises(EmbeddingResponseError, match="Malformed"):
        await embedder.embed(["text"])


async def test_api_embedder_wrong_vector_count_raises_response_error() -> None:
    # Arrange
    embedder = _api_embedder(lambda request: _embeddings_response([[1.0, 0.0]]))

    # Act / Assert
    with pytest.raises(EmbeddingResponseError, match="count"):
        await embedder.embed(["one", "two"])


async def test_hashing_embedder_is_deterministic_and_unit_length() -> None:
    # Arrange
    embedder = HashingEmbedder(dim=256)

    # Act
    first = await embedder.embed(["Монтаж оборудования выполняется по инструкции"])
    second = await embedder.embed(["Монтаж оборудования выполняется по инструкции"])
    other = await embedder.embed(["Совершенно другой текст про закупки"])

    # Assert
    assert first == second
    assert len(first[0]) == 256
    assert math.isclose(sum(value * value for value in first[0]), 1.0, rel_tol=1e-9)
    assert first[0] != other[0]


async def test_hashing_embedder_empty_text_yields_zero_vector() -> None:
    # Arrange
    embedder = HashingEmbedder()

    # Act
    vectors = await embedder.embed([""])

    # Assert
    assert vectors == [[0.0] * 384]


async def test_hashing_embedder_rejects_small_dim() -> None:
    # Act / Assert
    with pytest.raises(ValueError, match="dim"):
        HashingEmbedder(dim=32)


def test_normalize_zero_vector_stays_zero() -> None:
    # Act / Assert
    assert _normalize([0.0, 0.0]) == [0.0, 0.0]


def test_api_embedder_dimension_is_decided_by_the_service() -> None:
    # Arrange
    embedder = _api_embedder(lambda request: httpx.Response(200, json={"data": []}))

    # Act / Assert
    assert embedder.dim == 0
