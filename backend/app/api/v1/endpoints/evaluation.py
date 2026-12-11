"""Batch evaluation of the RAG system over an uploaded check-question set."""

from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, BackgroundTasks, File, Form, Path, Query, UploadFile, status
from fastapi.responses import Response

from app.api.deps import EvaluationRunnerDep, EvaluationServiceDep
from app.core.config import settings
from app.core.exceptions import PayloadTooLargeError
from app.schemas.evaluation import (
    EvaluationResultsResponse,
    EvaluationRunListResponse,
    EvaluationRunRead,
)
from app.schemas.knowledge import EnterpriseId

router = APIRouter(
    prefix="/enterprises/{enterprise_id}/evaluations",
    tags=["evaluation"],
)

RunIdPath = Annotated[int, Path(ge=1, le=2_147_483_647)]
ExportFormat = Literal["xlsx", "csv", "jsonl"]


@router.post(
    "/runs",
    response_model=EvaluationRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a question file and start a batch run",
)
async def create_run(
    enterprise_id: EnterpriseId,
    service: EvaluationServiceDep,
    runner: EvaluationRunnerDep,
    background_tasks: BackgroundTasks,
    file: Annotated[UploadFile, File(description="Question set in .xlsx or .jsonl format")],
    team: Annotated[str | None, Form(max_length=100)] = None,
) -> EvaluationRunRead:
    content = await file.read(settings.knowledge_max_upload_bytes + 1)
    await file.close()
    if len(content) > settings.knowledge_max_upload_bytes:
        raise PayloadTooLargeError("Question file is too large")

    run = await service.create_run(
        enterprise_id=enterprise_id,
        filename=file.filename or "questions.jsonl",
        content=content,
        team_name=team,
    )
    background_tasks.add_task(runner, run.id, enterprise_id)
    return await service.get_run_read(enterprise_id, run.id)


@router.get(
    "/runs",
    response_model=EvaluationRunListResponse,
    summary="List batch runs of one enterprise",
)
async def list_runs(
    enterprise_id: EnterpriseId,
    service: EvaluationServiceDep,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> EvaluationRunListResponse:
    items, total = await service.list_runs(enterprise_id, offset=offset, limit=limit)
    return EvaluationRunListResponse(items=items, total=total, offset=offset, limit=limit)


@router.get(
    "/runs/{run_id}",
    response_model=EvaluationRunRead,
    summary="Progress and metrics of one batch run",
)
async def get_run(
    enterprise_id: EnterpriseId,
    run_id: RunIdPath,
    service: EvaluationServiceDep,
) -> EvaluationRunRead:
    return await service.get_run_read(enterprise_id, run_id)


@router.get(
    "/runs/{run_id}/results",
    response_model=EvaluationResultsResponse,
    summary="Result rows of one batch run",
)
async def list_results(
    enterprise_id: EnterpriseId,
    run_id: RunIdPath,
    service: EvaluationServiceDep,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> EvaluationResultsResponse:
    return await service.list_results(enterprise_id, run_id, offset=offset, limit=limit)


@router.get(
    "/runs/{run_id}/export",
    summary="Download results as xlsx, csv or jsonl",
    response_class=Response,
)
async def export_results(
    enterprise_id: EnterpriseId,
    run_id: RunIdPath,
    service: EvaluationServiceDep,
    export_format: Annotated[ExportFormat, Query(alias="format")] = "xlsx",
) -> Response:
    exported = await service.export(enterprise_id, run_id, export_format)
    return Response(
        content=exported.content,
        media_type=exported.media_type,
        headers={
            "Content-Disposition": _content_disposition(exported.filename),
            "X-Result-Filename": quote(exported.filename, safe=""),
        },
    )


@router.post(
    "/runs/{run_id}/rerun",
    response_model=EvaluationRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="Repeat a run with the same questions and no manual input",
)
async def rerun(
    enterprise_id: EnterpriseId,
    run_id: RunIdPath,
    service: EvaluationServiceDep,
    runner: EvaluationRunnerDep,
    background_tasks: BackgroundTasks,
    team: Annotated[str | None, Form(max_length=100)] = None,
) -> EvaluationRunRead:
    run = await service.rerun(enterprise_id, run_id, team_name=team)
    background_tasks.add_task(runner, run.id, enterprise_id)
    return await service.get_run_read(enterprise_id, run.id)


def _content_disposition(filename: str) -> str:
    fallback = filename.encode("ascii", "ignore").decode("ascii") or "results"
    return f"attachment; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename, safe='')}"
