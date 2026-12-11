"""Shared fixtures with an isolated in-memory database and knowledge storage."""

import os
from collections.abc import AsyncIterator
from pathlib import Path

# The repository may contain a local Compose .env; tests must not inherit it.
os.environ["APP_ENV"] = "test"
os.environ["S3_ENABLED"] = "false"
os.environ["DATABASE_URL"] = "sqlite+aiosqlite://"
os.environ["LLM_API_KEY"] = ""
# Hundreds of test requests share one client IP; rate limiting is exercised
# separately in dedicated middleware tests with its own app instance.
os.environ["RATE_LIMIT_PER_MINUTE"] = "0"

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app import models  # noqa: F401  # Registers ORM models on Base.metadata.
from app.db.base import Base
from app.db.session import get_session
from app.knowledge.storage import KnowledgeStorage
from app.main import app


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Yield a session factory bound to a fresh in-memory SQLite database."""
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    yield factory
    await engine.dispose()


@pytest.fixture
def storage(tmp_path: Path) -> KnowledgeStorage:
    """Yield an isolated knowledge storage rooted in a temporary directory."""
    knowledge_storage = KnowledgeStorage(tmp_path / "knowledge")
    knowledge_storage.ensure_layout()
    return knowledge_storage


@pytest.fixture
async def client(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncClient]:
    """Yield an HTTP client with the database session dependency overridden."""

    async def override_get_session() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_session] = override_get_session
    transport = ASGITransport(app=app)

    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

    app.dependency_overrides.clear()
