"""Writes knowledge chunk embeddings into the Qdrant vector index."""

import logging
from collections.abc import Sequence

from app.core.config import Settings
from app.integrations.embeddings import ApiEmbedder, Embedder, HashingEmbedder
from app.integrations.qdrant import QdrantClient
from app.models.knowledge import KnowledgeChunk
from app.repositories.knowledge import KnowledgeRepository
from app.services.retrieval import VectorSearchStage

logger = logging.getLogger(__name__)

# Embedding providers cap batch sizes; 64 keeps requests well inside limits.
_BATCH_SIZE = 64


class VectorIndexService:
    """Keeps the Qdrant collection in sync with stored knowledge chunks."""

    def __init__(self, qdrant: QdrantClient, embedder: Embedder) -> None:
        self._qdrant = qdrant
        self._embedder = embedder

    @property
    def collection(self) -> str:
        """Name of the Qdrant collection used for chunks."""
        return self._qdrant.collection

    async def index_chunks(self, chunks: Sequence[KnowledgeChunk]) -> int:
        """Embed and upsert chunks; returns the number of indexed chunks."""
        indexed = 0
        known = [chunk for chunk in chunks if chunk.content]
        for start in range(0, len(known), _BATCH_SIZE):
            batch = known[start : start + _BATCH_SIZE]
            vectors = await self._embedder.embed([chunk.content for chunk in batch])
            await self._qdrant.ensure_collection(self._embedder.dim)
            await self._qdrant.upsert(
                ids=[chunk.id for chunk in batch],
                vectors=vectors,
                payloads=[
                    {
                        "chunk_id": chunk.id,
                        "document_id": chunk.document_id,
                        "enterprise_id": chunk.enterprise_id,
                    }
                    for chunk in batch
                ],
            )
            indexed += len(batch)
        return indexed

    async def delete_document(self, document_id: int) -> None:
        """Drop every vector that belongs to one document."""
        await self._qdrant.delete_document_points(document_id)


def build_embedder(config: Settings) -> Embedder | None:
    """Return the configured embedding backend, or None when disabled.

    ``auto`` prefers an OpenAI-compatible API and falls back to the
    deterministic local embedder when no API is configured.
    """
    provider = config.embeddings_provider
    if provider == "off":
        return None
    if provider == "local":
        return HashingEmbedder(config.embeddings_dim)
    if config.embeddings_base_url and config.embeddings_model:
        return ApiEmbedder(
            base_url=config.embeddings_base_url,
            api_key=config.embeddings_api_key,
            model=config.embeddings_model,
            timeout=config.embeddings_timeout_seconds,
        )
    return HashingEmbedder(config.embeddings_dim)


def build_qdrant_client(config: Settings) -> QdrantClient | None:
    """Return the Qdrant client, or None when vector search is disabled."""
    if not config.vector_search_enabled or not config.qdrant_url:
        return None
    return QdrantClient(
        base_url=config.qdrant_url,
        api_key=config.qdrant_api_key,
        collection=config.qdrant_collection,
    )


def build_vector_index_service(config: Settings) -> VectorIndexService | None:
    """Return the vector index writer, or None when any part is disabled."""
    qdrant = build_qdrant_client(config)
    embedder = build_embedder(config)
    if qdrant is None or embedder is None:
        return None
    return VectorIndexService(qdrant, embedder)


def build_vector_search_stage(
    config: Settings,
    repository: KnowledgeRepository,
) -> VectorSearchStage | None:
    """Return the semantic retrieval stage, or None when disabled."""
    qdrant = build_qdrant_client(config)
    embedder = build_embedder(config)
    if qdrant is None or embedder is None:
        return None
    return VectorSearchStage(qdrant, embedder, repository)
