"""API tests for the vector index rebuild endpoint."""

from collections.abc import Sequence

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api import deps
from app.integrations.qdrant import QdrantError
from app.main import app
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument


class FakeVectorIndex:
    """Vector index double for the dependency override."""

    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls = 0

    @property
    def collection(self) -> str:
        return "knowledge_chunks"

    async def index_chunks(self, chunks: Sequence[KnowledgeChunk]) -> int:
        self.calls += 1
        if self.error is not None:
            raise self.error
        return len(chunks)


async def _seed_document(session_factory: async_sessionmaker[AsyncSession]) -> None:
    async with session_factory() as session:
        session.add(
            KnowledgeDocument(
                enterprise_id="acme",
                title="Документ",
                source_filename="doc.txt",
                source_path="external/doc.txt",
                content_hash="hash-1",
            )
        )
        await session.commit()
        session.add(
            KnowledgeChunk(
                enterprise_id="acme",
                document_id=1,
                chunk_index=0,
                page=1,
                section="Раздел",
                content="Монтаж оборудования по инструкции",
            )
        )
        await session.commit()


async def test_rebuild_returns_indexed_count(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    fake_index = FakeVectorIndex()
    app.dependency_overrides[deps.get_vector_index_service] = lambda: fake_index
    await _seed_document(session_factory)

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/vector-index/rebuild")

    # Assert
    assert response.status_code == 200
    assert response.json() == {"indexed": 1, "collection": "knowledge_chunks"}
    app.dependency_overrides.clear()


async def test_rebuild_conflicts_when_vector_search_disabled(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    monkeypatch.setattr(deps.settings, "vector_search_enabled", False)

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/vector-index/rebuild")

    # Assert
    assert response.status_code == 409


async def test_rebuild_maps_backend_failures_to_upstream_error(
    client: AsyncClient,
) -> None:
    # Arrange
    app.dependency_overrides[deps.get_vector_index_service] = lambda: FakeVectorIndex(
        QdrantError("boom")
    )

    # Act
    response = await client.post("/api/v1/enterprises/acme/knowledge/vector-index/rebuild")

    # Assert
    assert response.status_code == 502
    app.dependency_overrides.clear()
