"""Database access for batch evaluation runs and result rows."""

from collections.abc import Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.evaluation import EvaluationResult, EvaluationRun


class EvaluationRepository:
    """All SQLAlchemy operations for batch evaluation."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def add_run(self, run: EvaluationRun) -> EvaluationRun:
        self._session.add(run)
        await self._session.flush()
        return run

    async def get_run(self, enterprise_id: str, run_id: int) -> EvaluationRun | None:
        statement = select(EvaluationRun).where(
            EvaluationRun.id == run_id,
            EvaluationRun.enterprise_id == enterprise_id,
        )
        return await self._session.scalar(statement)

    async def list_runs(
        self,
        enterprise_id: str,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[EvaluationRun], int]:
        filters = (EvaluationRun.enterprise_id == enterprise_id,)
        total = await self._session.scalar(
            select(func.count()).select_from(EvaluationRun).where(*filters)
        )
        statement = (
            select(EvaluationRun)
            .where(*filters)
            .order_by(EvaluationRun.id.desc())
            .offset(offset)
            .limit(limit)
        )
        runs = (await self._session.scalars(statement)).all()
        return runs, int(total or 0)

    async def add_result(self, result: EvaluationResult) -> EvaluationResult:
        self._session.add(result)
        await self._session.flush()
        return result

    async def list_results(
        self,
        run_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[Sequence[EvaluationResult], int]:
        total = await self._session.scalar(
            select(func.count())
            .select_from(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
        )
        statement = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.position)
            .offset(offset)
            .limit(limit)
        )
        results = (await self._session.scalars(statement)).all()
        return results, int(total or 0)

    async def list_all_results(self, run_id: int) -> Sequence[EvaluationResult]:
        statement = (
            select(EvaluationResult)
            .where(EvaluationResult.run_id == run_id)
            .order_by(EvaluationResult.position)
        )
        return (await self._session.scalars(statement)).all()
