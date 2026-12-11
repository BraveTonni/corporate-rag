"""Pydantic contracts for the automated batch evaluation module."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.models.evaluation import EvaluationRunStatus


class QuestionItem(BaseModel):
    """One check question loaded from an xlsx or jsonl file.

    ``expected_answer`` and ``sources`` are optional service fields: they are used
    only for preliminary scoring and hit rate and are never sent to the RAG model.
    """

    model_config = ConfigDict(extra="ignore")

    id: int = Field(ge=1)
    question: str = Field(min_length=1, max_length=4000)
    category: str = ""
    difficulty: str = ""
    type: str = "факт"
    expected_answer: str | None = None
    sources: str | None = None


class EvaluationSourceRead(BaseModel):
    """A chunk that was included in the RAG answer context."""

    document_id: int
    document_title: str
    chunk_index: int
    page: int | None = None


class EvaluationResultRead(BaseModel):
    """One exported result row."""

    id: int
    question: str
    answer: str
    sources_found: list[str]
    latency_sec: float | None
    error: str | None
    category: str = ""
    difficulty: str = ""
    type: str = "факт"
    expected_answer: str | None = None
    sources_expected: str | None = None
    preliminary_score: int | None = None
    score_reason: str | None = None


class EvaluationRunRead(BaseModel):
    """Batch run state, progress and aggregate metrics."""

    id: int
    enterprise_id: str
    team_name: str
    source_filename: str
    status: EvaluationRunStatus
    total_questions: int
    processed_questions: int
    failed_questions: int
    error_message: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    hit_rate: float | None
    average_latency_sec: float | None
    preliminary_score_total: int
    preliminary_score_max: int
    scored_questions: int


class EvaluationRunListResponse(BaseModel):
    """Paginated batch run list."""

    items: list[EvaluationRunRead]
    total: int
    offset: int
    limit: int


class EvaluationResultsResponse(BaseModel):
    """Paginated result rows of one batch run."""

    run: EvaluationRunRead
    items: list[EvaluationResultRead]
    total: int
    offset: int
    limit: int
