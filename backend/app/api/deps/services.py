"""Application service dependencies (orchestration layer)."""

from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends

from app.api.deps.retrieval import KnowledgeRetrievalServiceDep, LLMClientDep
from app.api.deps.storage import (
    KnowledgeStorageDep,
    S3StorageDep,
    SessionDep,
    VectorIndexServiceDep,
)
from app.core.config import settings
from app.repositories.evaluation import EvaluationRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.evaluation import EvaluationService
from app.services.evaluation_jobs import run_evaluation_job
from app.services.knowledge import KnowledgeDocumentService
from app.services.rag import RagService


def get_knowledge_document_service(
    session: SessionDep,
    storage: KnowledgeStorageDep,
    s3: S3StorageDep,
    vector_index: VectorIndexServiceDep,
) -> KnowledgeDocumentService:
    """Build the knowledge document service."""
    return KnowledgeDocumentService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        s3=s3,
        vector_index=vector_index,
        chunk_size=settings.knowledge_chunk_size,
        chunk_overlap=settings.knowledge_chunk_overlap,
    )


KnowledgeDocumentServiceDep = Annotated[
    KnowledgeDocumentService,
    Depends(get_knowledge_document_service),
]


def get_rag_service(
    retrieval: KnowledgeRetrievalServiceDep,
    llm: LLMClientDep,
) -> RagService:
    """Build the grounded answer service."""
    return RagService(retrieval=retrieval, llm=llm, model=settings.llm_model)


RagServiceDep = Annotated[RagService, Depends(get_rag_service)]


def get_evaluation_service(session: SessionDep) -> EvaluationService:
    """Build the batch evaluation service."""
    return EvaluationService(
        repository=EvaluationRepository(session),
        session=session,
        team_name=settings.evaluation_team_name,
        question_timeout_seconds=settings.evaluation_question_timeout_seconds,
        run_timeout_seconds=settings.evaluation_run_timeout_seconds,
        max_questions=settings.evaluation_max_questions,
    )


EvaluationServiceDep = Annotated[EvaluationService, Depends(get_evaluation_service)]

EvaluationRunner = Callable[[int, str], Awaitable[None]]


def get_evaluation_runner() -> EvaluationRunner:
    """Return the background job that executes a batch run."""
    return run_evaluation_job


EvaluationRunnerDep = Annotated[EvaluationRunner, Depends(get_evaluation_runner)]
