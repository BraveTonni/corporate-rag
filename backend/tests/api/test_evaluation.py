"""API tests for the batch evaluation module."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.deps import get_evaluation_runner
from app.core.config import settings
from app.main import app
from app.repositories.evaluation import EvaluationRepository
from app.services.evaluation import EvaluationService
from app.services.rag import RagAnswer, RagSource

RunCall = tuple[int, str]


def question_set(count: int = 2) -> bytes:
    """Build a JSONL question set."""
    lines = [
        json.dumps(
            {
                "id": index + 1,
                "question": f"Вопрос {index + 1}?",
                "category": "Команды удалённой диагностики",
                "expected_answer": f"pwd {10000 + index}",
                "sources": "Комманды.xlsx",
            },
            ensure_ascii=False,
        )
        for index in range(count)
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def rag_answer(answer: str = "pwd 10000") -> RagAnswer:
    """Build a grounded answer."""
    return RagAnswer(
        answer=answer,
        insufficient=False,
        model="test",
        documents_used=1,
        retrieved_chunks=1,
        sources=[
            RagSource(
                enterprise_id="acme",
                document_id=1,
                document_title="Комманды",
                chunk_index=0,
                page=1,
                score=1.0,
                excerpt="pwd 10000",
            )
        ],
    )


class FakeRag:
    """Answerer double for API tests."""

    async def ask(
        self,
        enterprise_id: str,
        question: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> RagAnswer:
        return rag_answer()


def install_runner(calls: list[RunCall]) -> Callable[[int, str], Awaitable[None]]:
    """Override the background runner and record scheduled runs."""

    async def runner(run_id: int, enterprise_id: str) -> None:
        calls.append((run_id, enterprise_id))

    app.dependency_overrides[get_evaluation_runner] = lambda: runner
    return runner


async def upload_run(
    client: AsyncClient,
    content: bytes | None = None,
    *,
    filename: str = "questions.jsonl",
    team: str = "Команда 3",
) -> dict[str, object]:
    """Upload a question file and return the response payload."""
    response = await client.post(
        "/api/v1/enterprises/acme/evaluations/runs",
        files={"file": (filename, content or question_set(2), "application/octet-stream")},
        data={"team": team},
    )
    assert response.status_code == 201, response.text
    return response.json()


async def execute_run(
    session_factory: async_sessionmaker[AsyncSession],
    run_id: int,
) -> None:
    """Run the batch synchronously through the service."""
    async with session_factory() as session:
        service = EvaluationService(
            repository=EvaluationRepository(session),
            session=session,
            team_name="Команда 3",
        )
        await service.execute(run_id, "acme", FakeRag())


async def test_upload_starts_background_run(client: AsyncClient) -> None:
    # Arrange
    calls: list[RunCall] = []
    install_runner(calls)

    # Act
    payload = await upload_run(client)

    # Assert
    assert payload["status"] == "pending"
    assert payload["total_questions"] == 2
    assert payload["team_name"] == "Команда 3"
    assert calls == [(1, "acme")]


async def test_upload_rejects_invalid_file(client: AsyncClient) -> None:
    # Arrange
    calls: list[RunCall] = []
    install_runner(calls)

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/evaluations/runs",
        files={"file": ("questions.txt", b"data", "text/plain")},
    )

    # Assert
    assert response.status_code == 400
    assert response.json()["code"] == "bad_request"
    assert calls == []


async def test_upload_rejects_oversized_file(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    calls: list[RunCall] = []
    install_runner(calls)
    monkeypatch.setattr(settings, "knowledge_max_upload_bytes", 5)

    # Act
    response = await client.post(
        "/api/v1/enterprises/acme/evaluations/runs",
        files={"file": ("questions.jsonl", b"0123456789", "application/octet-stream")},
    )

    # Assert
    assert response.status_code == 413
    assert calls == []


async def test_list_and_get_runs_are_enterprise_scoped(client: AsyncClient) -> None:
    # Arrange
    install_runner([])
    payload = await upload_run(client)
    run_id = int(payload["id"])

    # Act
    listing = await client.get("/api/v1/enterprises/acme/evaluations/runs")
    detail = await client.get(f"/api/v1/enterprises/acme/evaluations/runs/{run_id}")
    foreign = await client.get(f"/api/v1/enterprises/other/evaluations/runs/{run_id}")

    # Assert
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    assert detail.status_code == 200
    assert detail.json()["id"] == run_id
    assert foreign.status_code == 404


async def test_results_and_exports(
    client: AsyncClient,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    install_runner([])
    payload = await upload_run(client)
    run_id = int(payload["id"])
    await execute_run(session_factory, run_id)

    # Act
    results = await client.get(f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/results")
    xlsx = await client.get(
        f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/export?format=xlsx"
    )
    csv_file = await client.get(
        f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/export?format=csv"
    )
    jsonl = await client.get(
        f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/export?format=jsonl"
    )

    # Assert
    assert results.status_code == 200
    body = results.json()
    assert body["run"]["status"] == "completed"
    assert body["total"] == 2
    assert body["items"][0]["id"] == 1
    assert body["items"][0]["sources_found"] == ["Комманды — чанк 0, стр. 1"]

    assert xlsx.status_code == 200
    assert xlsx.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument")
    assert "filename*=UTF-8''" in xlsx.headers["content-disposition"]
    assert xlsx.content.startswith(b"PK")

    assert csv_file.status_code == 200
    assert csv_file.content.startswith(b"\xef\xbb\xbf")
    assert "id;question;answer" in csv_file.content.decode("utf-8-sig")

    assert jsonl.status_code == 200
    rows = [json.loads(line) for line in jsonl.content.decode("utf-8").splitlines()]
    assert rows[0]["id"] == 1


async def test_export_rejects_unknown_format(client: AsyncClient) -> None:
    # Arrange
    install_runner([])
    payload = await upload_run(client)
    run_id = int(payload["id"])

    # Act
    response = await client.get(
        f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/export?format=yaml"
    )

    # Assert
    assert response.status_code == 422


async def test_rerun_schedules_a_new_run(client: AsyncClient) -> None:
    # Arrange
    calls: list[RunCall] = []
    install_runner(calls)
    payload = await upload_run(client)
    run_id = int(payload["id"])

    # Act
    response = await client.post(
        f"/api/v1/enterprises/acme/evaluations/runs/{run_id}/rerun",
        data={"team": "Команда 3"},
    )

    # Assert
    assert response.status_code == 201
    assert response.json()["id"] != run_id
    assert response.json()["total_questions"] == 2
    assert calls == [(run_id, "acme"), (run_id + 1, "acme")]


async def test_rerun_unknown_run_returns_404(client: AsyncClient) -> None:
    # Arrange
    install_runner([])

    # Act
    response = await client.post("/api/v1/enterprises/acme/evaluations/runs/999/rerun")

    # Assert
    assert response.status_code == 404


async def test_missing_run_and_results_return_404(client: AsyncClient) -> None:
    # Act
    detail = await client.get("/api/v1/enterprises/acme/evaluations/runs/999")
    results = await client.get("/api/v1/enterprises/acme/evaluations/runs/999/results")

    # Assert
    assert detail.status_code == 404
    assert results.status_code == 404
