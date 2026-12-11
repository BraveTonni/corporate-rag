"""Tests for the Qdrant REST client using ``httpx.MockTransport``."""

import httpx
import pytest

from app.integrations.qdrant import QdrantClient, QdrantError, QdrantResponseError


def _client(handler) -> QdrantClient:
    return QdrantClient(
        base_url="http://qdrant.test:6333",
        api_key="qkey",
        collection="knowledge_chunks",
        transport=httpx.MockTransport(handler),
    )


def _collection_body(dim: int) -> dict[str, object]:
    return {
        "result": {"config": {"params": {"vectors": {"size": dim, "distance": "Cosine"}}}},
        "status": "ok",
    }


async def test_ensure_collection_creates_missing_collection() -> None:
    # Arrange
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if request.method == "GET":
            return httpx.Response(404)
        return httpx.Response(200, json={"result": {"status": "ok"}})

    client = _client(handler)

    # Act
    await client.ensure_collection(384)

    # Assert
    assert requests[-1].method == "PUT"
    assert "collections/knowledge_chunks" in str(requests[-1].url)
    assert requests[-1].headers["api-key"] == "qkey"
    assert b'"size":384' in requests[-1].read()


async def test_ensure_collection_accepts_matching_dim() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(200, json=_collection_body(384)))

    # Act / Assert
    await client.ensure_collection(384)


async def test_ensure_collection_rejects_dim_mismatch() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(200, json=_collection_body(1536)))

    # Act / Assert
    with pytest.raises(QdrantError, match="vector size"):
        await client.ensure_collection(384)


async def test_ensure_collection_malformed_body_raises_response_error() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(200, json={"result": {}}))

    # Act / Assert
    with pytest.raises(QdrantResponseError, match="Malformed"):
        await client.ensure_collection(384)


async def test_ensure_collection_maps_timeout_and_http_errors() -> None:
    # Arrange
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("slow")

    def http_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    # Act / Assert
    with pytest.raises(QdrantError, match="timed out"):
        await _client(timeout_handler).ensure_collection(384)
    with pytest.raises(QdrantError, match="failed"):
        await _client(http_handler).ensure_collection(384)


async def test_upsert_puts_points_and_waits() -> None:
    # Arrange
    captured: dict[httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"result": {"status": "ok"}})

    client = _client(handler)

    # Act
    await client.upsert(
        ids=[1, 2],
        vectors=[[1.0, 0.0], [0.0, 1.0]],
        payloads=[{"chunk_id": 1}, {"chunk_id": 2}],
    )

    # Assert
    request = captured["request"]
    assert request.method == "PUT"
    assert "wait=true" in str(request.url)
    assert b'"chunk_id":1' in request.read()


async def test_upsert_rejects_unequal_inputs() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(200, json={}))

    # Act / Assert
    with pytest.raises(QdrantError, match="equal lengths"):
        await client.upsert(ids=[1], vectors=[[1.0, 0.0], [0.0, 1.0]], payloads=[{}])


async def test_search_parses_hits_and_sends_filters() -> None:
    # Arrange
    captured: dict[httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(
            200,
            json={
                "result": [
                    {"id": 7, "score": 0.93, "payload": {"chunk_id": 7}},
                    {"id": 9, "score": 0.81, "payload": None},
                ]
            },
        )

    client = _client(handler)

    # Act
    hits = await client.search(
        [0.1, 0.2],
        limit=5,
        enterprise_ids=["acme"],
        document_ids=[3, 4],
    )

    # Assert
    assert [hit.id for hit in hits] == [7, 9]
    assert hits[0].score == pytest.approx(0.93)
    assert hits[0].payload == {"chunk_id": 7}
    assert hits[1].payload == {}
    body = captured["request"].read()
    assert b'"any":["acme"]' in body
    assert b'"any":[3,4]' in body


async def test_search_without_filters_sends_no_filter() -> None:
    # Arrange
    captured: dict[httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"result": []})

    client = _client(handler)

    # Act
    hits = await client.search([0.5], limit=3)

    # Assert
    assert hits == []
    assert b"filter" not in captured["request"].read()


async def test_search_zero_limit_skips_request() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:  # pragma: no cover
        raise AssertionError("no request expected")

    # Act / Assert
    assert await _client(handler).search([0.5], limit=0) == []


async def test_search_malformed_result_raises_response_error() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(200, json={"result": [{"id": "x"}]}))

    # Act / Assert
    with pytest.raises(QdrantResponseError, match="Malformed"):
        await client.search([0.5], limit=1)


async def test_delete_document_points_sends_filter() -> None:
    # Arrange
    captured: dict[httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json={"result": {"status": "ok"}})

    client = _client(handler)

    # Act
    await client.delete_document_points(11)

    # Assert
    request = captured["request"]
    assert "points/delete" in str(request.url)
    assert b'"value":11' in request.read()


async def test_request_maps_http_and_timeout_failures() -> None:
    # Arrange
    def timeout_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow")

    def http_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    def server_error(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500)

    def bad_json(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"not-json")

    # Act / Assert
    with pytest.raises(QdrantError, match="timed out"):
        await _client(timeout_handler).search([0.5], limit=1)
    with pytest.raises(QdrantError, match="failed"):
        await _client(http_handler).search([0.5], limit=1)
    with pytest.raises(QdrantResponseError, match="500"):
        await _client(server_error).search([0.5], limit=1)
    with pytest.raises(QdrantResponseError, match="Malformed"):
        await _client(bad_json).search([0.5], limit=1)


async def test_client_without_api_key_sends_no_header() -> None:
    # Arrange
    captured: dict[httpx.Request] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["request"] = request
        return httpx.Response(200, json=_collection_body(8))

    client = QdrantClient(
        base_url="http://qdrant.test",
        api_key=None,
        collection="c",
        transport=httpx.MockTransport(handler),
    )

    # Act
    await client.ensure_collection(8)

    # Assert
    assert captured["request"].headers.get("api-key") is None
    assert client.collection == "c"


async def test_ensure_collection_non_success_raises_response_error() -> None:
    # Arrange
    client = _client(lambda request: httpx.Response(503))

    # Act / Assert
    with pytest.raises(QdrantResponseError, match="collection check"):
        await client.ensure_collection(384)
