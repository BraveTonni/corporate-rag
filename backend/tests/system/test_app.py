"""Tests for the application factory and lifespan resource management."""

from pathlib import Path

import pytest
from fastapi import FastAPI

import app.main as main_module


async def test_lifespan_prepares_storage_bucket_tables_and_dispose(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Arrange
    events: list[object] = []

    class FakeStorage:
        def __init__(self, base_dir: Path) -> None:
            self.base_dir = base_dir
            events.append(("storage", base_dir))

        def ensure_layout(self) -> None:
            events.append("layout")

    class FakeS3:
        def ensure_bucket(self) -> None:
            events.append("bucket")

    async def fake_init_db() -> None:
        events.append("init_db")

    async def fake_dispose() -> None:
        events.append("dispose")

    monkeypatch.setattr(main_module, "KnowledgeStorage", FakeStorage)
    monkeypatch.setattr(main_module, "get_configured_s3_storage", lambda: FakeS3())
    monkeypatch.setattr(main_module, "init_db", fake_init_db)
    monkeypatch.setattr(main_module, "dispose_engine", fake_dispose)
    monkeypatch.setattr(main_module.settings, "knowledge_dir", tmp_path)
    monkeypatch.setattr(main_module.settings, "auto_create_tables", True)

    # Act
    async with main_module.lifespan(FastAPI()):
        events.append("inside")

    # Assert
    assert events == [
        ("storage", tmp_path),
        "layout",
        "bucket",
        "init_db",
        "inside",
        "dispose",
    ]


async def test_lifespan_skips_optional_resources(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Arrange
    events: list[str] = []

    class FakeStorage:
        def __init__(self, _base_dir: Path) -> None:
            pass

        def ensure_layout(self) -> None:
            events.append("layout")

    async def fake_init_db() -> None:
        events.append("init_db")

    async def fake_dispose() -> None:
        events.append("dispose")

    monkeypatch.setattr(main_module, "KnowledgeStorage", FakeStorage)
    monkeypatch.setattr(main_module, "get_configured_s3_storage", lambda: None)
    monkeypatch.setattr(main_module, "init_db", fake_init_db)
    monkeypatch.setattr(main_module, "dispose_engine", fake_dispose)
    monkeypatch.setattr(main_module.settings, "knowledge_dir", tmp_path)
    monkeypatch.setattr(main_module.settings, "auto_create_tables", False)

    # Act
    async with main_module.lifespan(FastAPI()):
        events.append("inside")

    # Assert
    assert events == ["layout", "inside", "dispose"]


async def test_lifespan_configures_logging(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    # Arrange
    configured: list[str] = []

    class FakeStorage:
        def __init__(self, _base_dir: Path) -> None:
            pass

        def ensure_layout(self) -> None:
            pass

    async def fake_dispose() -> None:
        pass

    monkeypatch.setattr(main_module, "KnowledgeStorage", FakeStorage)
    monkeypatch.setattr(main_module, "configure_logging", configured.append)
    monkeypatch.setattr(main_module, "get_configured_s3_storage", lambda: None)
    monkeypatch.setattr(main_module, "dispose_engine", fake_dispose)
    monkeypatch.setattr(main_module.settings, "knowledge_dir", tmp_path)
    monkeypatch.setattr(main_module.settings, "auto_create_tables", False)
    monkeypatch.setattr(main_module.settings, "log_level", "DEBUG")

    # Act
    async with main_module.lifespan(FastAPI()):
        pass

    # Assert
    assert configured == ["DEBUG"]


def test_create_app_configures_metadata_and_routes(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(main_module.settings, "app_name", "Test API")
    monkeypatch.setattr(main_module.settings, "app_version", "9.9.9")
    monkeypatch.setattr(main_module.settings, "debug", True)

    # Act
    application = main_module.create_app()

    # Assert
    assert application.title == "Test API"
    assert application.version == "9.9.9"
    assert application.debug is True
    schema = application.openapi()
    routes = schema["paths"]
    assert "/health" in routes
    assert any(path.startswith("/api/v1") for path in routes)


def test_create_app_hides_api_docs_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange: the public schema must not be reachable in production.
    monkeypatch.setattr(main_module.settings, "app_env", "production")

    # Act
    application = main_module.create_app()

    # Assert
    assert application.docs_url is None
    assert application.redoc_url is None
    assert application.openapi_url is None


def test_create_app_serves_api_docs_outside_production(monkeypatch: pytest.MonkeyPatch) -> None:
    # Arrange
    monkeypatch.setattr(main_module.settings, "app_env", "test")

    # Act
    application = main_module.create_app()

    # Assert
    assert application.docs_url == "/docs"
    assert application.redoc_url == "/redoc"
    assert application.openapi_url == "/openapi.json"
