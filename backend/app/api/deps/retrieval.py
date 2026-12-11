"""RAG pipeline dependencies: LLM client and hybrid retrieval with reranking."""

from typing import Annotated

from fastapi import Depends

from app.api.deps.storage import SessionDep
from app.core.config import settings
from app.integrations.llm import LLMClient
from app.repositories.knowledge import KnowledgeRepository
from app.services.rerank import build_reranker
from app.services.retrieval import HybridRetrievalService, KnowledgeRetrievalService
from app.services.vector_index import build_vector_search_stage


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


def get_retrieval_service(session: SessionDep, llm: LLMClientDep) -> HybridRetrievalService:
    """Build the hybrid (lexical + vector) retrieval pipeline with reranking."""
    repository = KnowledgeRepository(session)
    lexical = KnowledgeRetrievalService(
        repository=repository,
        top_k=settings.rag_top_k,
        max_chunks_per_document=settings.rag_max_chunks_per_document,
        min_score=settings.rag_min_score,
    )
    vector = build_vector_search_stage(settings, repository)
    reranker = build_reranker(settings, llm)
    return HybridRetrievalService(
        lexical=lexical,
        vector=vector,
        reranker=reranker,
        top_k=settings.rag_top_k,
        max_chunks_per_document=settings.rag_max_chunks_per_document,
        candidates=settings.rag_rerank_candidates,
    )


KnowledgeRetrievalServiceDep = Annotated[
    HybridRetrievalService,
    Depends(get_retrieval_service),
]
