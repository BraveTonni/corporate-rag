"""ORM models for automated batch evaluation of the RAG system."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class EvaluationRunStatus(StrEnum):
    """Lifecycle of one batch run."""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class EvaluationRun(Base):
    """One execution of a question file against the RAG system."""

    __tablename__ = "evaluation_runs"
    __table_args__ = (
        Index("ix_evaluation_runs_enterprise_created", "enterprise_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    enterprise_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    team_name: Mapped[str] = mapped_column(String(100), nullable=False, default="team")
    source_filename: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default=EvaluationRunStatus.PENDING.value,
        index=True,
    )
    total_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    processed_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_questions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, default=None)
    questions_json: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=None)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now().astimezone(),
    )

    results: Mapped[list["EvaluationResult"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class EvaluationResult(Base):
    """Captured answer, sources, latency and error for one question."""

    __tablename__ = "evaluation_results"
    __table_args__ = (
        UniqueConstraint("run_id", "position", name="uq_evaluation_results_run_position"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        ForeignKey("evaluation_runs.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question_id: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    difficulty: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    question_type: Mapped[str] = mapped_column(String(50), nullable=False, default="факт")
    expected_answer: Mapped[str | None] = mapped_column(Text, default=None)
    sources_expected: Mapped[str | None] = mapped_column(Text, default=None)
    answer: Mapped[str] = mapped_column(Text, nullable=False, default="")
    sources_found_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    latency_sec: Mapped[float | None] = mapped_column(Float, default=None)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    preliminary_score: Mapped[int | None] = mapped_column(Integer, default=None)
    score_reason: Mapped[str | None] = mapped_column(Text, default=None)

    run: Mapped[EvaluationRun] = relationship(back_populates="results")
