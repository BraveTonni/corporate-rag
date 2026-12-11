"""Batch evaluation of the RAG system over a check-question set.

The service never forwards ``expected_answer``, ``sources`` or any other service
field to the model: only the question text is passed to :meth:`RagService.ask`.
"""

from __future__ import annotations

import asyncio
import csv
import io
import json
import logging
import re
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal, Protocol, cast

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import AppError, BadRequestError, NotFoundError
from app.knowledge.questionnaire import load_questions
from app.knowledge.scoring import compute_hit_rate, score_answer
from app.models.evaluation import (
    EvaluationResult,
    EvaluationRun,
    EvaluationRunStatus,
)
from app.repositories.evaluation import EvaluationRepository
from app.schemas.evaluation import (
    EvaluationResultRead,
    EvaluationResultsResponse,
    EvaluationRunRead,
    QuestionItem,
)
from app.services.rag import RagAnswer, RagSource

logger = logging.getLogger(__name__)

ExportFormat = Literal["xlsx", "csv", "jsonl"]

RESULT_HEADERS = (
    "id",
    "question",
    "answer",
    "sources_found",
    "latency_sec",
    "error",
    "category",
    "difficulty",
    "type",
    "expected_answer",
    "sources_expected",
    "preliminary_score",
    "score_reason",
)

XLSX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MEDIA_TYPE = "text/csv; charset=utf-8"
JSONL_MEDIA_TYPE = "application/x-ndjson"
MEDIA_TYPES: dict[str, str] = {
    "xlsx": XLSX_MEDIA_TYPE,
    "csv": CSV_MEDIA_TYPE,
    "jsonl": JSONL_MEDIA_TYPE,
}

_SAFE_TEAM = re.compile(r"[^0-9A-Za-zА-Яа-яЁё_-]+")


class Answerer(Protocol):
    """Anything able to answer one question over the knowledge base."""

    async def ask(
        self,
        enterprise_id: str,
        question: str,
        top_k: int | None = None,
        document_ids: list[int] | None = None,
    ) -> RagAnswer: ...


@dataclass(frozen=True)
class ExportedFile:
    """A generated result file ready to be sent to the browser."""

    content: bytes
    filename: str
    media_type: str


@dataclass(frozen=True)
class _QuestionOutcome:
    answer: str
    sources: list[str]
    latency_sec: float
    error: str | None
    insufficient: bool


@dataclass(frozen=True)
class _Summary:
    hit_rate: float | None
    average_latency_sec: float | None
    preliminary_score_total: int
    preliminary_score_max: int
    scored_questions: int


class EvaluationService:
    """Create, execute, read and export batch runs."""

    def __init__(
        self,
        repository: EvaluationRepository,
        session: AsyncSession,
        *,
        team_name: str = "team",
        question_timeout_seconds: float = 60.0,
        run_timeout_seconds: float = 1800.0,
        max_questions: int = 500,
    ) -> None:
        self._repository = repository
        self._session = session
        self._team_name = team_name
        self._question_timeout = question_timeout_seconds
        self._run_timeout = run_timeout_seconds
        self._max_questions = max_questions

    async def create_run(
        self,
        enterprise_id: str,
        filename: str,
        content: bytes,
        team_name: str | None = None,
    ) -> EvaluationRun:
        """Parse the uploaded question file and persist a pending run."""
        items = load_questions(filename, content, self._max_questions)
        return await self._new_run(
            enterprise_id,
            source_filename=Path(filename).name or "questions.jsonl",
            items=items,
            team_name=team_name,
        )

    async def rerun(
        self,
        enterprise_id: str,
        run_id: int,
        team_name: str | None = None,
    ) -> EvaluationRun:
        """Create a fresh run from questions stored by a previous run."""
        source = await self.get_run(enterprise_id, run_id)
        try:
            payload = json.loads(source.questions_json)
            items = [QuestionItem.model_validate(item) for item in payload]
        except (ValueError, TypeError) as exc:
            raise BadRequestError("Не удалось восстановить вопросы предыдущего прогона") from exc
        return await self._new_run(
            enterprise_id,
            source_filename=source.source_filename,
            items=items,
            team_name=team_name or source.team_name,
        )

    async def get_run(self, enterprise_id: str, run_id: int) -> EvaluationRun:
        """Return one run or raise a not-found error."""
        run = await self._repository.get_run(enterprise_id, run_id)
        if run is None:
            raise NotFoundError(f"Evaluation run with id={run_id} not found")
        return run

    async def get_run_read(self, enterprise_id: str, run_id: int) -> EvaluationRunRead:
        """Return one run with progress and aggregate metrics."""
        run = await self.get_run(enterprise_id, run_id)
        results = await self._repository.list_all_results(run.id)
        return _run_read(run, _summarize(results))

    async def list_runs(
        self,
        enterprise_id: str,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[list[EvaluationRunRead], int]:
        """Return paginated runs with metrics."""
        runs, total = await self._repository.list_runs(enterprise_id, offset=offset, limit=limit)
        items: list[EvaluationRunRead] = []
        for run in runs:
            results = await self._repository.list_all_results(run.id)
            items.append(_run_read(run, _summarize(results)))
        return items, total

    async def list_results(
        self,
        enterprise_id: str,
        run_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> EvaluationResultsResponse:
        """Return paginated result rows together with run state."""
        run = await self.get_run(enterprise_id, run_id)
        rows, total = await self._repository.list_results(run.id, offset=offset, limit=limit)
        all_rows = await self._repository.list_all_results(run.id)
        return EvaluationResultsResponse(
            run=_run_read(run, _summarize(all_rows)),
            items=[_result_read(row) for row in rows],
            total=total,
            offset=offset,
            limit=limit,
        )

    async def export(
        self,
        enterprise_id: str,
        run_id: int,
        export_format: ExportFormat,
    ) -> ExportedFile:
        """Build a result file in xlsx, csv or jsonl format."""
        run = await self.get_run(enterprise_id, run_id)
        rows = await self._repository.list_all_results(run.id)
        if export_format == "xlsx":
            content = _export_xlsx(run, rows)
        elif export_format == "csv":
            content = _export_csv(rows)
        elif export_format == "jsonl":
            content = _export_jsonl(rows)
        else:  # pragma: no cover - guarded by the API enum.
            raise BadRequestError("Unsupported export format")

        timestamp = (run.finished_at or run.created_at or datetime.now(UTC)).strftime(
            "%Y-%m-%d_%H-%M-%S"
        )
        safe_team = _safe_team(run.team_name)
        filename = f"results_{safe_team}_{timestamp}.{export_format}"
        return ExportedFile(
            content=content,
            filename=filename,
            media_type=MEDIA_TYPES[export_format],
        )

    async def execute(
        self,
        run_id: int,
        enterprise_id: str,
        rag: Answerer,
    ) -> None:
        """Run every question exactly once, in order, tolerating per-question failures."""
        run = await self._repository.get_run(enterprise_id, run_id)
        if run is None:
            logger.warning("Evaluation run %s was not found for execution", run_id)
            return
        if run.status != EvaluationRunStatus.PENDING.value:
            logger.info("Evaluation run %s is not pending; skipping", run_id)
            return

        run.status = EvaluationRunStatus.RUNNING.value
        run.started_at = _now()
        await self._session.commit()

        try:
            items = _decode_questions(run.questions_json)
            deadline = time.monotonic() + self._run_timeout
            for position, item in enumerate(items, start=1):
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    outcome = _QuestionOutcome(
                        answer="",
                        sources=[],
                        latency_sec=0.0,
                        error="timeout: превышен общий лимит времени прогона",
                        insufficient=False,
                    )
                else:
                    outcome = await self._ask_one(rag, enterprise_id, item, remaining)
                await self._store(run, position, item, outcome)

            run.status = EvaluationRunStatus.COMPLETED.value
            run.finished_at = _now()
            run.error_message = None
            await self._session.commit()
        except Exception:
            await self._session.rollback()
            await self._mark_failed(run_id, enterprise_id)
            logger.exception("Evaluation run %s failed", run_id)

    async def _ask_one(
        self,
        rag: Answerer,
        enterprise_id: str,
        item: QuestionItem,
        remaining: float,
    ) -> _QuestionOutcome:
        timeout = min(self._question_timeout, remaining)
        started = time.perf_counter()
        try:
            answer = await asyncio.wait_for(
                rag.ask(enterprise_id, item.question),
                timeout=timeout,
            )
        except TimeoutError:
            return _QuestionOutcome(
                answer="",
                sources=[],
                latency_sec=round(time.perf_counter() - started, 3),
                error=f"timeout: превышен таймаут вопроса {timeout:.0f} с",
                insufficient=False,
            )
        except AppError as exc:
            return _QuestionOutcome(
                answer="",
                sources=[],
                latency_sec=round(time.perf_counter() - started, 3),
                error=f"{exc.code}: {exc.message}",
                insufficient=False,
            )
        except Exception:
            logger.exception("Question %s failed during evaluation", item.id)
            return _QuestionOutcome(
                answer="",
                sources=[],
                latency_sec=round(time.perf_counter() - started, 3),
                error="internal_error: сбой при обработке вопроса",
                insufficient=False,
            )
        return _QuestionOutcome(
            answer=answer.answer,
            sources=[_format_source(source) for source in answer.sources],
            latency_sec=round(time.perf_counter() - started, 3),
            error=None,
            insufficient=answer.insufficient,
        )

    async def _store(
        self,
        run: EvaluationRun,
        position: int,
        item: QuestionItem,
        outcome: _QuestionOutcome,
    ) -> None:
        score = score_answer(item, outcome.answer, outcome.insufficient, outcome.error)
        await self._repository.add_result(
            EvaluationResult(
                run_id=run.id,
                position=position,
                question_id=item.id,
                question=item.question,
                category=item.category,
                difficulty=item.difficulty,
                question_type=item.type,
                expected_answer=item.expected_answer,
                sources_expected=item.sources,
                answer=outcome.answer,
                sources_found_json=json.dumps(outcome.sources, ensure_ascii=False),
                latency_sec=outcome.latency_sec,
                error=outcome.error,
                preliminary_score=score.score,
                score_reason=score.reason,
            )
        )
        run.processed_questions += 1
        if outcome.error:
            run.failed_questions += 1
        await self._session.commit()

    async def _mark_failed(self, run_id: int, enterprise_id: str) -> None:
        run = await self._repository.get_run(enterprise_id, run_id)
        if run is None:  # pragma: no cover - the row existed when the run started.
            return
        run.status = EvaluationRunStatus.FAILED.value
        run.finished_at = _now()
        run.error_message = "Прогон прерван внутренней ошибкой"
        await self._session.commit()

    async def _new_run(
        self,
        enterprise_id: str,
        source_filename: str,
        items: Sequence[QuestionItem],
        team_name: str | None,
    ) -> EvaluationRun:
        team = _clean_team(team_name) or _clean_team(self._team_name) or "team"
        run = EvaluationRun(
            enterprise_id=enterprise_id,
            team_name=team,
            source_filename=source_filename,
            status=EvaluationRunStatus.PENDING.value,
            total_questions=len(items),
            processed_questions=0,
            failed_questions=0,
            questions_json=json.dumps(
                [item.model_dump() for item in items],
                ensure_ascii=False,
            ),
        )
        await self._repository.add_run(run)
        await self._session.commit()
        await self._session.refresh(run)
        return run


def _now() -> datetime:
    return datetime.now(UTC)


def _clean_team(value: str | None) -> str:
    text = (value or "").strip()
    return text[:100]


def _safe_team(value: str) -> str:
    cleaned = _SAFE_TEAM.sub("_", value).strip("_")
    return cleaned or "team"


def _format_source(source: RagSource) -> str:
    label = f"{source.document_title} — чанк {source.chunk_index}"
    if source.page:
        label += f", стр. {source.page}"
    return label


def _decode_questions(payload: str) -> list[QuestionItem]:
    raw = json.loads(payload)
    return [QuestionItem.model_validate(item) for item in raw]


def _decode_sources(payload: str) -> list[str]:
    try:
        raw = json.loads(payload)
    except (ValueError, TypeError):
        return []
    if not isinstance(raw, list):
        return []
    return [str(item) for item in cast(list[Any], raw)]


def _result_read(row: EvaluationResult) -> EvaluationResultRead:
    return EvaluationResultRead(
        id=row.question_id,
        question=row.question,
        answer=row.answer,
        sources_found=_decode_sources(row.sources_found_json),
        latency_sec=row.latency_sec,
        error=row.error,
        category=row.category,
        difficulty=row.difficulty,
        type=row.question_type,
        expected_answer=row.expected_answer,
        sources_expected=row.sources_expected,
        preliminary_score=row.preliminary_score,
        score_reason=row.score_reason,
    )


def _summarize(rows: Sequence[EvaluationResult]) -> _Summary:
    latencies = [row.latency_sec for row in rows if row.latency_sec is not None]
    scores = [row.preliminary_score for row in rows if row.preliminary_score is not None]
    hit_rate = compute_hit_rate(
        [(row.sources_expected, _decode_sources(row.sources_found_json)) for row in rows]
    )
    return _Summary(
        hit_rate=hit_rate.rate,
        average_latency_sec=round(sum(latencies) / len(latencies), 3) if latencies else None,
        preliminary_score_total=sum(scores),
        preliminary_score_max=len(scores) * 2,
        scored_questions=len(scores),
    )


def _run_read(run: EvaluationRun, summary: _Summary) -> EvaluationRunRead:
    try:
        status = EvaluationRunStatus(run.status)
    except ValueError:  # pragma: no cover - the column is written by this service only.
        status = EvaluationRunStatus.FAILED
    return EvaluationRunRead(
        id=run.id,
        enterprise_id=run.enterprise_id,
        team_name=run.team_name,
        source_filename=run.source_filename,
        status=status,
        total_questions=run.total_questions,
        processed_questions=run.processed_questions,
        failed_questions=run.failed_questions,
        error_message=run.error_message,
        created_at=run.created_at,
        started_at=run.started_at,
        finished_at=run.finished_at,
        hit_rate=summary.hit_rate,
        average_latency_sec=summary.average_latency_sec,
        preliminary_score_total=summary.preliminary_score_total,
        preliminary_score_max=summary.preliminary_score_max,
        scored_questions=summary.scored_questions,
    )


def _row_values(row: EvaluationResult) -> list[object]:
    return [
        row.question_id,
        row.question,
        row.answer,
        "; ".join(_decode_sources(row.sources_found_json)),
        row.latency_sec if row.latency_sec is not None else "",
        row.error or "",
        row.category,
        row.difficulty,
        row.question_type,
        row.expected_answer or "",
        row.sources_expected or "",
        row.preliminary_score if row.preliminary_score is not None else "",
        row.score_reason or "",
    ]


def _export_xlsx(run: EvaluationRun, rows: Sequence[EvaluationResult]) -> bytes:
    workbook = Workbook()
    summary = workbook.worksheets[0]
    summary.title = "Сводка"

    metrics = _summary_metrics(run, rows)
    summary.append(["Показатель", "Значение"])
    for name, value in metrics:
        summary.append([name, value])
    summary.append([])
    summary.append(
        [
            "Примечание",
            "Предварительные баллы носят справочный характер: итоговую оценку "
            "выставляет жюри по памятке проверяющего.",
        ]
    )
    _style_sheet(summary, width=48)
    summary.column_dimensions["B"].width = 80

    results = workbook.create_sheet("Результаты")
    results.append(list(RESULT_HEADERS))
    for row in rows:
        results.append(_row_values(row))
    results.freeze_panes = "A2"
    results.auto_filter.ref = results.dimensions
    for column, width in enumerate((8, 60, 80, 45, 12, 32, 28, 12, 12, 45, 45, 18, 45), start=1):
        letter = get_column_letter(column)
        results.column_dimensions[letter].width = width
        for cell in results[letter]:
            cell.alignment = Alignment(vertical="top", wrap_text=True)
    for cell in results[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="3F5F8F")
    results.row_dimensions[1].height = 24

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _summary_metrics(
    run: EvaluationRun,
    rows: Sequence[EvaluationResult],
) -> list[tuple[str, object]]:
    summary = _summarize(rows)
    return [
        ("Команда", run.team_name),
        ("Файл вопросов", run.source_filename),
        ("Статус", run.status),
        ("Вопросов всего", run.total_questions),
        ("Обработано", run.processed_questions),
        ("Ошибок", run.failed_questions),
        ("Источник прогона", f"run #{run.id}"),
        ("Создан", _format_dt(run.created_at)),
        ("Начат", _format_dt(run.started_at)),
        ("Завершён", _format_dt(run.finished_at)),
        (
            "Среднее время ответа, с",
            summary.average_latency_sec if summary.average_latency_sec is not None else "",
        ),
        ("Hit rate", summary.hit_rate if summary.hit_rate is not None else "нет данных"),
        (
            "Предварительный балл",
            f"{summary.preliminary_score_total} из {summary.preliminary_score_max}",
        ),
        ("Вопросов с баллом", summary.scored_questions),
    ]


def _format_dt(value: datetime | None) -> str:
    return value.strftime("%Y-%m-%d %H:%M:%S") if value else ""


def _style_sheet(worksheet: Worksheet, width: int) -> None:
    worksheet.column_dimensions["A"].width = width
    for cell in worksheet[1]:
        cell.font = Font(bold=True)
    for row in worksheet.iter_rows(min_row=2):
        for cell in row:
            cell.alignment = Alignment(vertical="top", wrap_text=True)


def _export_csv(rows: Sequence[EvaluationResult]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";", lineterminator="\r\n")
    writer.writerow(RESULT_HEADERS)
    for row in rows:
        writer.writerow(_row_values(row))
    return buffer.getvalue().encode("utf-8-sig")


def _export_jsonl(rows: Sequence[EvaluationResult]) -> bytes:
    lines: list[str] = []
    for row in rows:
        payload = {
            "id": row.question_id,
            "question": row.question,
            "answer": row.answer,
            "sources_found": _decode_sources(row.sources_found_json),
            "latency_sec": row.latency_sec,
            "error": row.error,
            "category": row.category,
            "difficulty": row.difficulty,
            "type": row.question_type,
            "expected_answer": row.expected_answer,
            "sources_expected": row.sources_expected,
            "preliminary_score": row.preliminary_score,
            "score_reason": row.score_reason,
        }
        lines.append(json.dumps(payload, ensure_ascii=False))
    return ("\n".join(lines) + ("\n" if lines else "")).encode("utf-8")
