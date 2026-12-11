"""Tests for the batch evaluation service and result export."""

from __future__ import annotations

import asyncio
import io
import json
from collections.abc import AsyncIterator
from typing import cast

import pytest
from openpyxl import load_workbook
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.exceptions import BadRequestError, NotFoundError, ServiceUnavailableError
from app.models.evaluation import EvaluationResult
from app.repositories.evaluation import EvaluationRepository
from app.schemas.evaluation import QuestionItem
from app.services.evaluation import (
    RESULT_HEADERS,
    Answerer,
    EvaluationService,
    _decode_sources,
    _result_read,
)
from app.services.rag import RagAnswer, RagSource


def question_set(count: int = 2) -> bytes:
    """Build a JSONL question set with expected answers."""
    lines = [
        json.dumps(
            {
                "id": index + 1,
                "question": f"Вопрос {index + 1}?",
                "category": "Команды удалённой диагностики",
                "difficulty": "базовый",
                "type": "факт",
                "expected_answer": f"pwd {10000 + index}",
                "sources": "Комманды.xlsx",
            },
            ensure_ascii=False,
        )
        for index in range(count)
    ]
    return ("\n".join(lines) + "\n").encode("utf-8")


def rag_answer(
    answer: str = "pwd 10000",
    *,
    insufficient: bool = False,
    pages: tuple[int | None, ...] = (1,),
) -> RagAnswer:
    """Build a grounded answer with one source per page entry."""
    sources = [
        RagSource(
            enterprise_id="acme",
            document_id=1,
            document_title="Комманды",
            chunk_index=index,
            page=page,
            score=1.0,
            excerpt="pwd 10000",
        )
        for index, page in enumerate(pages)
    ]
    return RagAnswer(
        answer=answer,
        insufficient=insufficient,
        model="test",
        documents_used=1,
        retrieved_chunks=len(sources),
        sources=sources,
    )


class FakeRag:
    """Answerer double that returns queued outcomes or raises queued errors."""

    def __init__(self, outcomes: list[object]) -> None:
        self.outcomes = outcomes
        self.calls: list[str] = []

    async def ask(
        self,
        enterprise_id: str,
        question: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> RagAnswer:
        self.calls.append(question)
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return cast(RagAnswer, outcome)


class SlowRag(FakeRag):
    """Answerer double that never finishes within the question timeout."""

    async def ask(
        self,
        enterprise_id: str,
        question: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> RagAnswer:
        self.calls.append(question)
        await asyncio.sleep(1)
        return rag_answer()


async def make_service(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    team_name: str = "Команда 3",
    question_timeout_seconds: float = 5.0,
    run_timeout_seconds: float = 60.0,
) -> AsyncIterator[tuple[EvaluationService, AsyncSession]]:
    """Yield a service bound to a fresh session."""
    async with session_factory() as session:
        service = EvaluationService(
            repository=EvaluationRepository(session),
            session=session,
            team_name=team_name,
            question_timeout_seconds=question_timeout_seconds,
            run_timeout_seconds=run_timeout_seconds,
            max_questions=10,
        )
        yield service, session


async def test_create_run_persists_questions_and_progress(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        # Act
        run = await service.create_run(
            "acme",
            "questions.jsonl",
            question_set(2),
            team_name="Команда 3",
        )

        # Assert
        assert run.id == 1
        assert run.status == "pending"
        assert run.total_questions == 2
        assert run.team_name == "Команда 3"
        assert "Вопрос 1?" in run.questions_json

        read = await service.get_run_read("acme", run.id)
        assert read.processed_questions == 0
        assert read.preliminary_score_total == 0
        assert read.hit_rate is None

        items, total = await service.list_runs("acme")
        assert total == 1
        assert items[0].id == run.id


async def test_rerun_copies_stored_questions(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        first = await service.create_run("acme", "questions.jsonl", question_set(2))

        # Act
        second = await service.rerun("acme", first.id, team_name="Другая")

        # Assert
        assert second.id != first.id
        assert second.team_name == "Другая"
        assert second.total_questions == 2
        assert second.status == "pending"
        assert second.questions_json == first.questions_json


async def test_rerun_rejects_corrupted_questions(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))
        run.questions_json = "{not json"
        await session.commit()

        # Act / Assert
        with pytest.raises(BadRequestError, match="восстановить вопросы"):
            await service.rerun("acme", run.id)


async def test_execute_happy_path_records_answers_sources_and_scores(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(2))
        rag = FakeRag(
            [
                rag_answer("Выполните pwd 10000", pages=(1, 2)),
                rag_answer("Команда: pwd 10001", pages=(None,)),
            ]
        )

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        assert rag.calls == ["Вопрос 1?", "Вопрос 2?"]
        read = await service.get_run_read("acme", run.id)
        assert read.status == "completed"
        assert read.processed_questions == 2
        assert read.failed_questions == 0
        assert read.preliminary_score_total == 4
        assert read.preliminary_score_max == 4
        assert read.scored_questions == 2
        assert read.hit_rate == 1.0
        assert read.average_latency_sec is not None

        results = await service.list_results("acme", run.id)
        assert [row.id for row in results.items] == [1, 2]
        assert results.items[0].sources_found == [
            "Комманды — чанк 0, стр. 1",
            "Комманды — чанк 1, стр. 2",
        ]
        assert results.items[1].sources_found == ["Комманды — чанк 0"]
        assert results.items[0].error is None
        assert results.items[0].latency_sec is not None


async def test_execute_continues_after_per_question_failures(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(3))
        rag = FakeRag(
            [
                RuntimeError("boom"),
                ServiceUnavailableError("LLM is not configured"),
                rag_answer("pwd 10002"),
            ]
        )

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        read = await service.get_run_read("acme", run.id)
        assert read.status == "completed"
        assert read.processed_questions == 3
        assert read.failed_questions == 2
        assert read.scored_questions == 1

        results = await service.list_results("acme", run.id)
        assert results.items[0].error == "internal_error: сбой при обработке вопроса"
        assert results.items[1].error == "service_unavailable: LLM is not configured"
        assert results.items[2].error is None
        assert results.items[0].preliminary_score is None


async def test_execute_records_question_timeout(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory, question_timeout_seconds=0.01):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))
        rag = SlowRag([])

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        results = await service.list_results("acme", run.id)
        assert results.items[0].error is not None
        assert results.items[0].error.startswith("timeout: превышен таймаут вопроса")
        assert results.items[0].answer == ""


async def test_execute_stops_at_overall_run_deadline(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory, run_timeout_seconds=-1.0):
        run = await service.create_run("acme", "questions.jsonl", question_set(2))
        rag = FakeRag([rag_answer(), rag_answer()])

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        assert rag.calls == []
        results = await service.list_results("acme", run.id)
        assert all(
            row.error == "timeout: превышен общий лимит времени прогона" for row in results.items
        )
        read = await service.get_run_read("acme", run.id)
        assert read.status == "completed"
        assert read.failed_questions == 2


async def test_execute_ignores_non_pending_run(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))
        run.status = "running"
        await session.commit()
        rag = FakeRag([rag_answer()])

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        assert rag.calls == []
        results = await service.list_results("acme", run.id)
        assert results.total == 0


async def test_execute_ignores_missing_run(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        # Act
        await service.execute(999, "acme", cast(Answerer, FakeRag([])))

        # Assert
        assert (await service.list_runs("acme"))[1] == 0


async def test_execute_marks_run_failed_on_internal_error(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))

        async def boom(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("database is down")

        monkeypatch.setattr(service, "_store", boom)

        # Act
        await service.execute(run.id, "acme", cast(Answerer, FakeRag([rag_answer()])))

        # Assert
        read = await service.get_run_read("acme", run.id)
        assert read.status == "failed"
        assert read.error_message == "Прогон прерван внутренней ошибкой"


async def test_rerun_keeps_team_when_not_overridden(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        first = await service.create_run("acme", "questions.jsonl", question_set(1))

        # Act
        second = await service.rerun("acme", first.id)

        # Assert
        assert second.team_name == first.team_name


async def test_create_run_uses_default_team_and_filename(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory, team_name="  "):
        # Act
        run = await service.create_run("acme", "questions.jsonl", question_set(1))

        # Assert
        assert run.team_name == "team"


async def test_get_run_rejects_unknown_id(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        # Act / Assert
        with pytest.raises(NotFoundError):
            await service.get_run_read("acme", 42)


async def test_list_results_paginates(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(3))
        await service.execute(
            run.id,
            "acme",
            cast(Answerer, FakeRag([rag_answer(), rag_answer(), rag_answer()])),
        )

        # Act
        page = await service.list_results("acme", run.id, offset=1, limit=1)

        # Assert
        assert page.total == 3
        assert page.offset == 1
        assert len(page.items) == 1
        assert page.items[0].id == 2


async def test_export_xlsx_csv_and_jsonl(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run(
            "acme", "questions.jsonl", question_set(2), team_name="Команда 3"
        )
        await service.execute(
            run.id,
            "acme",
            cast(Answerer, FakeRag([rag_answer(), rag_answer()])),
        )

        # Act
        xlsx = await service.export("acme", run.id, "xlsx")
        csv_file = await service.export("acme", run.id, "csv")
        jsonl = await service.export("acme", run.id, "jsonl")

        # Assert
        assert xlsx.filename.startswith("results_Команда_3_")
        assert xlsx.filename.endswith(".xlsx")
        workbook = load_workbook(io.BytesIO(xlsx.content))
        assert workbook.sheetnames == ["Сводка", "Результаты"]
        sheet = workbook["Результаты"]
        headers = [cell.value for cell in sheet[1]]
        assert headers == list(RESULT_HEADERS)
        assert sheet["A2"].value == 1
        assert "Комманды" in sheet["D2"].value

        text = csv_file.content.decode("utf-8-sig")
        assert csv_file.filename.endswith(".csv")
        assert text.splitlines()[0].split(";") == list(RESULT_HEADERS)

        rows = [json.loads(line) for line in jsonl.content.decode("utf-8").splitlines()]
        assert jsonl.filename.endswith(".jsonl")
        assert rows[0]["id"] == 1
        assert rows[0]["sources_found"] == ["Комманды — чанк 0, стр. 1"]
        assert rows[0]["preliminary_score"] == 2


async def test_export_rejects_unknown_run(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        # Act / Assert
        with pytest.raises(NotFoundError):
            await service.export("acme", 42, "csv")


async def test_export_rejects_unknown_format(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))

        # Act / Assert
        with pytest.raises(BadRequestError):
            await service.export("acme", run.id, "yaml")  # type: ignore[arg-type]


async def test_run_read_handles_unknown_status(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))
        run.status = "mystery"
        await session.commit()

        # Act
        read = await service.get_run_read("acme", run.id)

        # Assert
        assert read.status == "failed"


def test_decode_sources_handles_invalid_payloads() -> None:
    # Assert
    assert _decode_sources("not json") == []
    assert _decode_sources('{"a": 1}') == []
    assert _decode_sources('["a", 1]') == ["a", "1"]


def test_result_read_survives_invalid_sources() -> None:
    # Arrange
    row = EvaluationResult(
        run_id=1,
        position=1,
        question_id=3,
        question="Вопрос?",
        answer="Ответ",
        sources_found_json="not json",
        category="",
        difficulty="",
        question_type="факт",
    )

    # Act
    read = _result_read(row)

    # Assert
    assert read.id == 3
    assert read.sources_found == []


async def test_question_item_expected_fields_are_not_sent_to_rag(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async for service, _session in make_service(session_factory):
        run = await service.create_run("acme", "questions.jsonl", question_set(1))
        rag = FakeRag([rag_answer()])

        # Act
        await service.execute(run.id, "acme", cast(Answerer, rag))

        # Assert
        assert rag.calls == ["Вопрос 1?"]
        source = QuestionItem.model_validate(json.loads(run.questions_json)[0])
        assert source.expected_answer == "pwd 10000"
        assert source.sources == "Комманды.xlsx"
