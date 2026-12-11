"""Tests for the background evaluation job and the RAG service factory."""

from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.services import evaluation_jobs
from app.services.rag_factory import build_rag_service


def test_get_evaluation_runner_returns_background_job() -> None:
    # Arrange
    from app.api.deps import get_evaluation_runner

    # Act
    runner = get_evaluation_runner()

    # Assert
    assert runner is evaluation_jobs.run_evaluation_job


async def test_build_rag_service_uses_settings(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    config = Settings(
        rag_top_k=3,
        rag_max_chunks_per_document=2,
        rag_min_score=0.5,
        llm_base_url="https://llm.example.com/v1",
        llm_api_key="secret",
        llm_model="test-model",
    )

    # Act
    async with session_factory() as session:
        service = build_rag_service(session, config)

    # Assert
    assert service._retrieval._top_k == 3
    assert service._retrieval._max_chunks_per_document == 2
    assert service._retrieval._lexical._min_score == 0.5
    assert service._model == "test-model"


class _FakeSession:
    async def __aenter__(self) -> object:
        return object()

    async def __aexit__(self, *_args: object) -> bool:
        return False


class _FakeService:
    executed: list[tuple[int, str, object]] = []
    fail = False

    def __init__(self, **_kwargs: object) -> None:
        self._kwargs = _kwargs

    async def execute(self, run_id: int, enterprise_id: str, rag: object) -> None:
        if self.fail:
            raise RuntimeError("evaluation failed")
        self.executed.append((run_id, enterprise_id, rag))


async def test_run_evaluation_job_executes_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    _FakeService.executed = []
    _FakeService.fail = False
    monkeypatch.setattr(evaluation_jobs, "async_session_factory", lambda: _FakeSession())
    monkeypatch.setattr(evaluation_jobs, "EvaluationRepository", lambda _session: "repo")
    monkeypatch.setattr(evaluation_jobs, "EvaluationService", _FakeService)
    monkeypatch.setattr(evaluation_jobs, "build_rag_service", lambda _session, _config: "rag")

    # Act
    await evaluation_jobs.run_evaluation_job(7, "acme")

    # Assert
    assert _FakeService.executed == [(7, "acme", "rag")]


async def test_run_evaluation_job_logs_failures(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    # Arrange
    _FakeService.fail = True
    monkeypatch.setattr(evaluation_jobs, "async_session_factory", lambda: _FakeSession())
    monkeypatch.setattr(evaluation_jobs, "EvaluationRepository", lambda _session: "repo")
    monkeypatch.setattr(evaluation_jobs, "EvaluationService", _FakeService)
    monkeypatch.setattr(evaluation_jobs, "build_rag_service", lambda _session, _config: "rag")

    # Act
    await evaluation_jobs.run_evaluation_job(8, "acme")

    # Assert
    assert "Evaluation job failed for run 8" in caplog.text
