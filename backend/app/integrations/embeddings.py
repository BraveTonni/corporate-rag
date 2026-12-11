"""Embedding backends for semantic (vector) retrieval.

Two backends share one interface:

- :class:`ApiEmbedder` calls any OpenAI-compatible ``POST /embeddings`` endpoint
  (for example a self-hosted embedding service).
- :class:`HashingEmbedder` is a deterministic local fallback: hashed bag of
  word stems. It needs no network or model download, which keeps the hybrid
  search functional in offline environments and tests; it is a lexical-style
  approximation, not a true semantic encoder.

Both return unit-length vectors so that Qdrant cosine distance behaves
consistently across backends.
"""

import hashlib
import math
from collections import Counter
from typing import Protocol

import httpx

from app.knowledge.search import tokenize


class EmbeddingError(Exception):
    """Base class for embedding backend failures."""


class EmbeddingNotConfiguredError(EmbeddingError):
    """The embedding backend is disabled or missing required settings."""


class EmbeddingTimeoutError(EmbeddingError):
    """The embedding backend did not answer in time."""


class EmbeddingResponseError(EmbeddingError):
    """The embedding backend returned an unusable response."""


class Embedder(Protocol):
    """Common interface of the embedding backends."""

    @property
    def dim(self) -> int:
        """Dimensionality of the produced vectors."""
        ...

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Return one vector per input text, in input order."""
        ...


class ApiEmbedder:
    """Embedding client for OpenAI-compatible ``/embeddings`` endpoints."""

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        self._timeout = timeout
        self._transport = transport

    @property
    def dim(self) -> int:
        """The dimensionality is decided by the remote model."""
        return 0

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed the batch and return unit-length vectors in input order."""
        if not texts:
            return []
        payload = {"model": self._model, "input": texts}
        headers: dict[str, str] = {}
        api_key = (self._api_key or "").strip()
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        try:
            async with httpx.AsyncClient(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = await client.post(
                    f"{self._base_url}/embeddings", json=payload, headers=headers
                )
        except httpx.TimeoutException as exc:
            raise EmbeddingTimeoutError("Embedding request timed out") from exc
        except httpx.HTTPError as exc:
            raise EmbeddingError("Embedding request failed") from exc

        if not response.is_success:
            raise EmbeddingResponseError(f"Embedding service returned HTTP {response.status_code}")
        try:
            data = response.json()["data"]
            vectors = [item["embedding"] for item in data]
        except (KeyError, TypeError, ValueError) as exc:
            raise EmbeddingResponseError("Malformed embedding response") from exc
        if len(vectors) != len(texts):
            raise EmbeddingResponseError("Embedding count does not match the input")
        return [_normalize(vector) for vector in vectors]


class HashingEmbedder:
    """Deterministic local embedding via the hashing trick over word stems.

    Tokens are stemmed by the same tokenizer as BM25, hashed into ``dim``
    buckets with a signed update and weighted by sublinear term frequency.
    The result is a lexical-semantics approximation: texts that share stems
    land close together, which keeps hybrid retrieval meaningful without any
    external service.
    """

    def __init__(self, dim: int = 384) -> None:
        if dim < 64:
            raise ValueError("HashingEmbedder dim must be at least 64")
        self._dim = dim

    @property
    def dim(self) -> int:
        """Dimensionality of the produced vectors."""
        return self._dim

    async def embed(self, texts: list[str]) -> list[list[float]]:
        """Embed the batch deterministically, one unit-length vector per text."""
        return [self._embed_one(text) for text in texts]

    def _embed_one(self, text: str) -> list[float]:
        buckets = [0.0] * self._dim
        frequencies = Counter(tokenize(text))
        for token, count in frequencies.items():
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            position = int.from_bytes(digest, "big") % self._dim
            sign = 1.0 if digest[0] % 2 == 0 else -1.0
            buckets[position] += sign * (1.0 + math.log(count))
        return _normalize(buckets)


def _normalize(vector: list[float]) -> list[float]:
    """Scale the vector to unit length (zero vectors stay zero)."""
    norm = math.sqrt(sum(value * value for value in vector))
    if norm == 0.0:
        return vector
    return [value / norm for value in vector]
