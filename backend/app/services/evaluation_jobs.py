"""Background execution of a batch evaluation run."""

import logging

from app.core.config import settings
from app.db.session import async_session_factory
from app.repositories.evaluation import EvaluationRepository
from app.services.evaluation import EvaluationService
from app.services.rag_factory import build_rag_service

logger = logging.getLogger(__name__)


async def run_evaluation_job(run_id: int, enterprise_id: str) -> None:
    """Execute a pending run in its own database session."""
    async with async_session_factory() as session:
        service = EvaluationService(
            repository=EvaluationRepository(session),
            session=session,
            team_name=settings.evaluation_team_name,
            question_timeout_seconds=settings.evaluation_question_timeout_seconds,
            run_timeout_seconds=settings.evaluation_run_timeout_seconds,
            max_questions=settings.evaluation_max_questions,
        )
        rag = build_rag_service(session, settings)
        try:
            await service.execute(run_id, enterprise_id, rag)
        except Exception:
            logger.exception("Evaluation job failed for run %s", run_id)
