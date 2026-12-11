"""Build the grounded answer service outside the HTTP dependency graph."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.integrations.llm import LLMClient
from app.repositories.knowledge import KnowledgeRepository
from app.services.rag import RagService
from app.services.retrieval import KnowledgeRetrievalService


def build_rag_service(session: AsyncSession, config: Settings) -> RagService:
    """Assemble a :class:`RagService` for background jobs."""
    retrieval = KnowledgeRetrievalService(
        repository=KnowledgeRepository(session),
        top_k=config.rag_top_k,
        max_chunks_per_document=config.rag_max_chunks_per_document,
        min_score=config.rag_min_score,
    )
    llm = LLMClient(
        base_url=config.llm_base_url,
        api_key=config.llm_api_key,
        model=config.llm_model,
        timeout=config.llm_timeout_seconds,
        temperature=config.llm_temperature,
        max_tokens=config.llm_max_tokens,
    )
    return RagService(retrieval=retrieval, llm=llm, model=config.llm_model)
