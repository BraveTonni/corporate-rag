"""Tests for database session management and table initialization."""

import pytest
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import StaticPool

import app.db.init_db as init_db_module
import app.db.session as session_module
from app.db.base import Base
from app.db.init_db import init_db
from app.db.session import dispose_engine, get_session


async def test_init_db_creates_all_tables(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    engine = create_async_engine(
        "sqlite+aiosqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    monkeypatch.setattr(init_db_module, "engine", engine)

    # Act
    await init_db()

    # Assert
    async with engine.begin() as connection:
        tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
    assert "knowledge_documents" in tables
    assert "knowledge_chunks" in tables
    await engine.dispose()


async def test_get_session_yields_async_session() -> None:
    # Arrange
    sessions: list[AsyncSession] = []

    # Act
    async for session in get_session():
        sessions.append(session)
        break

    # Assert
    assert len(sessions) == 1
    assert isinstance(sessions[0], AsyncSession)
    await sessions[0].close()


async def test_dispose_engine_disposes_configured_engine(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    disposed: list[bool] = []

    class FakeEngine:
        async def dispose(self) -> None:
            disposed.append(True)

    monkeypatch.setattr(session_module, "engine", FakeEngine())

    # Act
    await dispose_engine()

    # Assert
    assert disposed == [True]


def test_models_register_metadata() -> None:
    # Arrange
    expected = {"knowledge_documents", "knowledge_chunks"}

    # Act
    tables = set(Base.metadata.tables)

    # Assert
    assert expected <= tables


@pytest.mark.parametrize("table", ["knowledge_documents", "knowledge_chunks"])
def test_metadata_contains_enterprise_column(table: str) -> None:
    # Arrange
    columns = Base.metadata.tables[table].columns

    # Act
    names = {column.name for column in columns}

    # Assert
    assert "enterprise_id" in names
