"""Reusable FastAPI dependencies."""

import secrets
from collections.abc import Awaitable, Callable
from typing import Annotated

from fastapi import Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.integrations.llm import LLMClient
from app.integrations.s3 import S3ObjectStorage, get_configured_s3_storage
from app.knowledge.storage import KnowledgeStorage
from app.repositories.evaluation import EvaluationRepository
from app.repositories.knowledge import KnowledgeRepository
from app.services.evaluation import EvaluationService
from app.services.evaluation_jobs import run_evaluation_job
from app.services.knowledge import KnowledgeDocumentService
from app.services.rag import RagService
from app.services.retrieval import KnowledgeRetrievalService

SessionDep = Annotated[AsyncSession, Depends(get_session)]


def require_api_key(
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
) -> None:
    """Require a valid API key when one is configured.

    Authentication is disabled while ``settings.api_key`` is unset so that
    loopback-only development stays friction-free; deployments must set it.
    """
    expected = settings.api_key
    if expected is None:
        return
    if x_api_key is None or not secrets.compare_digest(
        x_api_key.encode("utf-8"),
        expected.encode("utf-8"),
    ):
        raise HTTPException(status_code=401, detail="Missing or invalid API key")


ApiKeyDep = Depends(require_api_key)


def get_knowledge_storage() -> KnowledgeStorage:
    """Return storage rooted at the configured knowledge directory."""
    storage = KnowledgeStorage(settings.knowledge_dir)
    storage.ensure_layout()
    return storage


KnowledgeStorageDep = Annotated[KnowledgeStorage, Depends(get_knowledge_storage)]


def get_s3_storage() -> S3ObjectStorage | None:
    """Return the configured S3 storage or None when object storage is disabled."""
    return get_configured_s3_storage()


S3StorageDep = Annotated[S3ObjectStorage | None, Depends(get_s3_storage)]


def get_knowledge_document_service(
    session: SessionDep,
    storage: KnowledgeStorageDep,
    s3: S3StorageDep,
) -> KnowledgeDocumentService:
    """Build the knowledge document service."""
    return KnowledgeDocumentService(
        repository=KnowledgeRepository(session),
        session=session,
        storage=storage,
        s3=s3,
        chunk_size=settings.knowledge_chunk_size,
        chunk_overlap=settings.knowledge_chunk_overlap,
    )


KnowledgeDocumentServiceDep = Annotated[
    KnowledgeDocumentService,
    Depends(get_knowledge_document_service),
]


def get_retrieval_service(session: SessionDep) -> KnowledgeRetrievalService:
    """Build the BM25 retrieval service."""
    return KnowledgeRetrievalService(
        repository=KnowledgeRepository(session),
        top_k=settings.rag_top_k,
        max_chunks_per_document=settings.rag_max_chunks_per_document,
        min_score=settings.rag_min_score,
    )


KnowledgeRetrievalServiceDep = Annotated[
    KnowledgeRetrievalService,
    Depends(get_retrieval_service),
]


def get_llm_client() -> LLMClient:
    """Build the OpenAI-compatible LLM client from environment settings."""
    return LLMClient(
        base_url=settings.llm_base_url,
        api_key=settings.llm_api_key,
        model=settings.llm_model,
        timeout=settings.llm_timeout_seconds,
        temperature=settings.llm_temperature,
        max_tokens=settings.llm_max_tokens,
    )


LLMClientDep = Annotated[LLMClient, Depends(get_llm_client)]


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
