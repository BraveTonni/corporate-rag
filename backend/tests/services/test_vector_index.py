"""Tests for the vector index writer and its configuration builders."""

import pytest

from app.core.config import Settings
from app.integrations.embeddings import ApiEmbedder, EmbeddingError, HashingEmbedder
from app.integrations.qdrant import QdrantClient, QdrantError
from app.models.knowledge import KnowledgeChunk
from app.services.retrieval import VectorSearchStage
from app.services.vector_index import (
    VectorIndexService,
    build_embedder,
    build_qdrant_client,
    build_vector_index_service,
    build_vector_search_stage,
)


class FakeEmbedder:
    """Deterministic fake returning fixed vectors."""

    dim = 4

    def __init__(self) -> None:
        self.batches: list[list[str]] = []

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.batches.append(list(texts))
        return [[0.25, 0.25, 0.25, 0.25] for _ in texts]


class FakeQdrant:
    """Qdrant double recording calls."""

    def __init__(self) -> None:
        self.collection = "knowledge_chunks"
        self.ensured: list[int] = []
        self.upserts: list[dict[str, object]] = []
        self.deleted: list[int] = []

    async def ensure_collection(self, dim: int) -> None:
        self.ensured.append(dim)

    async def upsert(
        self,
        ids: list[int],
        vectors: list[list[float]],
        payloads: list[dict[str, object]],
    ) -> None:
        self.upserts.append({"ids": ids, "vectors": vectors, "payloads": payloads})

    async def delete_document_points(self, document_id: int) -> None:
        self.deleted.append(document_id)


def _chunk(chunk_id: int, content: str) -> KnowledgeChunk:
    return KnowledgeChunk(
        id=chunk_id,
        enterprise_id="acme",
        document_id=5,
        chunk_index=chunk_id,
        page=1,
        section="Раздел",
        content=content,
    )


async def test_index_chunks_upserts_batches_with_payloads() -> None:
    # Arrange
    embedder = FakeEmbedder()
    qdrant = FakeQdrant()
    service = VectorIndexService(qdrant, embedder)  # type: ignore[arg-type]
    chunks = [_chunk(1, "alpha"), _chunk(2, "beta"), _chunk(3, "")]

    # Act
    indexed = await service.index_chunks(chunks)

    # Assert: empty-content chunks are skipped entirely.
    assert indexed == 2
    assert embedder.batches == [["alpha", "beta"]]
    assert qdrant.ensured == [4]
    assert qdrant.upserts[0]["ids"] == [1, 2]
    assert qdrant.upserts[0]["payloads"][0]["document_id"] == 5  # type: ignore[index]
    assert service.collection == "knowledge_chunks"


async def test_delete_document_delegates_to_qdrant() -> None:
    # Arrange
    qdrant = FakeQdrant()
    service = VectorIndexService(qdrant, FakeEmbedder())  # type: ignore[arg-type]

    # Act
    await service.delete_document(9)

    # Assert
    assert qdrant.deleted == [9]


def test_build_embedder_respects_provider_modes() -> None:
    # Arrange
    api_config = Settings(  # type: ignore[arg-type]
        _env_file=None,
        embeddings_provider="api",
        embeddings_base_url="https://emb.test",
        embeddings_model="m",
    )

    # Act / Assert
    assert build_embedder(Settings(_env_file=None, embeddings_provider="off")) is None  # type: ignore[arg-type]
    assert isinstance(
        build_embedder(Settings(_env_file=None, embeddings_provider="local")),  # type: ignore[arg-type]
        HashingEmbedder,
    )
    assert isinstance(build_embedder(api_config), ApiEmbedder)


def test_build_embedder_auto_prefers_api_and_falls_back_to_local() -> None:
    # Arrange
    with_api = Settings(  # type: ignore[arg-type]
        _env_file=None,
        embeddings_provider="auto",
        embeddings_base_url="https://emb.test",
        embeddings_model="m",
    )

    # Act / Assert
    assert isinstance(build_embedder(with_api), ApiEmbedder)
    assert isinstance(
        build_embedder(Settings(_env_file=None)),  # type: ignore[arg-type]
        HashingEmbedder,
    )


def test_build_qdrant_client_requires_enabled_flag_and_url() -> None:
    # Arrange
    disabled = Settings(_env_file=None, vector_search_enabled=False)  # type: ignore[arg-type]
    no_url = Settings(_env_file=None, qdrant_url=None)  # type: ignore[arg-type]

    # Act / Assert
    assert build_qdrant_client(disabled) is None
    assert build_qdrant_client(no_url) is None
    assert isinstance(build_qdrant_client(Settings(_env_file=None)), QdrantClient)  # type: ignore[arg-type]


def test_build_vector_services_degrade_to_none_when_disabled() -> None:
    # Arrange
    config = Settings(_env_file=None, vector_search_enabled=False)  # type: ignore[arg-type]

    # Act / Assert
    assert build_vector_index_service(config) is None
    assert build_vector_search_stage(config, repository=None) is None  # type: ignore[arg-type]


def test_build_vector_services_return_instances_when_enabled() -> None:
    # Arrange
    config = Settings(_env_file=None, embeddings_provider="local")  # type: ignore[arg-type]

    # Act
    index_service = build_vector_index_service(config)
    stage = build_vector_search_stage(config, repository=None)  # type: ignore[arg-type]

    # Assert
    assert isinstance(index_service, VectorIndexService)
    assert isinstance(stage, VectorSearchStage)


async def test_index_chunks_propagates_backend_errors() -> None:
    # Arrange
    class FailingEmbedder(FakeEmbedder):
        async def embed(self, texts: list[str]) -> list[list[float]]:
            raise EmbeddingError("boom")

    class FailingQdrant(FakeQdrant):
        async def ensure_collection(self, dim: int) -> None:
            raise QdrantError("boom")

    # Act / Assert: both backend failure kinds surface to the caller.
    with pytest.raises(EmbeddingError):
        await VectorIndexService(FakeQdrant(), FailingEmbedder()).index_chunks(  # type: ignore[arg-type]
            [_chunk(1, "alpha")]
        )
    with pytest.raises(QdrantError):
        await VectorIndexService(FailingQdrant(), FakeEmbedder()).index_chunks(  # type: ignore[arg-type]
            [_chunk(1, "alpha")]
        )
