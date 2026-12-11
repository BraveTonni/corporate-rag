"""Thin async REST client for the Qdrant vector database.

Only the operations the hybrid retrieval needs: collection bootstrap, point
upsert/delete and KNN search. Transport injection mirrors the other
integration clients so tests can use ``httpx.MockTransport``.
"""

from dataclasses import dataclass
from typing import Any

import httpx


class QdrantError(Exception):
    """Base class for Qdrant client failures."""


class QdrantTimeoutError(QdrantError):
    """Qdrant did not answer in time."""


class QdrantResponseError(QdrantError):
    """Qdrant returned an unusable response."""


@dataclass(frozen=True)
class QdrantHit:
    """One nearest-neighbour result with its payload."""

    id: int
    score: float
    payload: dict[str, Any]


class QdrantClient:
    """Async client over the Qdrant HTTP API for one collection."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        collection: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._collection = collection
        self._timeout = timeout
        self._transport = transport

    @property
    def collection(self) -> str:
        """Name of the collection backing the knowledge chunks."""
        return self._collection

    async def ensure_collection(self, dim: int) -> None:
        """Create the collection when missing; validate its vector size."""
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.get(
                    f"{self._base_url}/collections/{self._collection}",
                    headers=self._headers(),
                )
        except httpx.TimeoutException as exc:
            raise QdrantTimeoutError("Qdrant request timed out") from exc
        except httpx.HTTPError as exc:
            raise QdrantError("Qdrant request failed") from exc

        if response.status_code == 404:
            await self._create_collection(dim)
            return
        if not response.is_success:
            raise QdrantResponseError(
                f"Qdrant returned HTTP {response.status_code} for collection check"
            )
        try:
            config = response.json()["result"]["config"]["params"]["vectors"]
            existing_dim = int(config["size"])
        except (KeyError, TypeError, ValueError) as exc:
            raise QdrantResponseError("Malformed Qdrant collection response") from exc
        if existing_dim != dim:
            raise QdrantError(
                f"Qdrant collection '{self._collection}' has vector size {existing_dim}, "
                f"but the embedding backend produces {dim}"
            )

    async def upsert(
        self,
        ids: list[int],
        vectors: list[list[float]],
        payloads: list[dict[str, Any]],
    ) -> None:
        """Insert or replace points and wait for the write to land."""
        if len(ids) != len(vectors) or len(ids) != len(payloads):
            raise QdrantError("Upsert inputs must have equal lengths")
        points = [
            {"id": point_id, "vector": vector, "payload": payload}
            for point_id, vector, payload in zip(ids, vectors, payloads, strict=True)
        ]
        await self._request("points", "PUT", {"points": points}, wait=True)

    async def search(
        self,
        vector: list[float],
        limit: int,
        enterprise_ids: list[str] | None = None,
        document_ids: list[int] | None = None,
    ) -> list[QdrantHit]:
        """Return the nearest points, optionally filtered by scope."""
        if limit <= 0:
            return []
        body: dict[str, Any] = {"vector": vector, "limit": limit, "with_payload": True}
        must: list[dict[str, Any]] = []
        if enterprise_ids is not None:
            must.append(
                {
                    "key": "enterprise_id",
                    "match": {"any": list(enterprise_ids)},
                }
            )
        if document_ids is not None:
            must.append(
                {
                    "key": "document_id",
                    "match": {"any": list(document_ids)},
                }
            )
        if must:
            body["filter"] = {"must": must}
        data = await self._request("points/search", "POST", body)
        try:
            result = data["result"]
            hits = [
                QdrantHit(
                    id=int(item["id"]),
                    score=float(item["score"]),
                    payload=item.get("payload") or {},
                )
                for item in result
            ]
        except (KeyError, TypeError, ValueError) as exc:
            raise QdrantResponseError("Malformed Qdrant search response") from exc
        return hits

    async def delete_document_points(self, document_id: int) -> None:
        """Remove every point that belongs to one document."""
        body = {"filter": {"must": [{"key": "document_id", "match": {"value": document_id}}]}}
        await self._request("points/delete", "POST", body, wait=True)

    async def _create_collection(self, dim: int) -> None:
        body: dict[str, Any] = {"vectors": {"size": dim, "distance": "Cosine"}}
        await self._request("", "PUT", body, path_prefix=f"collections/{self._collection}")

    async def _request(
        self,
        path: str,
        method: str,
        body: dict[str, Any],
        wait: bool = False,
        path_prefix: str | None = None,
    ) -> dict[str, Any]:
        prefix = (
            path_prefix
            if path_prefix is not None
            else (
                f"collections/{self._collection}/{path}"
                if path
                else f"collections/{self._collection}"
            )
        )
        url = f"{self._base_url}/{prefix.lstrip('/')}"
        if wait:
            url += "?wait=true"
        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.request(method, url, json=body, headers=self._headers())
        except httpx.TimeoutException as exc:
            raise QdrantTimeoutError("Qdrant request timed out") from exc
        except httpx.HTTPError as exc:
            raise QdrantError("Qdrant request failed") from exc
        if not response.is_success:
            raise QdrantResponseError(f"Qdrant returned HTTP {response.status_code}")
        try:
            return response.json()
        except ValueError as exc:
            raise QdrantResponseError("Malformed Qdrant response") from exc

    def _headers(self) -> dict[str, str]:
        headers: dict[str, str] = {}
        api_key = (self._api_key or "").strip()
        if api_key:
            headers["api-key"] = api_key
        return headers
