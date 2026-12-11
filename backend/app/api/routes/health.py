"""Health check endpoint."""

from fastapi import APIRouter

from app.core.config import settings
from app.knowledge.storage import ALLOWED_EXTENSIONS
from app.schemas.health import HealthResponse
from app.services.vector_index import build_vector_index_service

router = APIRouter(tags=["system"])


def _effective_reranker() -> str:
    """Report the reranking mode actually used (LLM degrades without a model)."""
    if settings.rag_reranker == "llm" and not (settings.llm_base_url and settings.llm_model):
        return "heuristic"
    return settings.rag_reranker


@router.get("/health", response_model=HealthResponse, summary="Liveness probe and capabilities")
async def health() -> HealthResponse:
    return HealthResponse(
        app=settings.app_name,
        version=settings.app_version,
        llm_configured=bool(settings.llm_base_url and settings.llm_model),
        mineru_configured=bool(settings.mineru_api_url),
        vector_search_configured=build_vector_index_service(settings) is not None,
        embeddings_provider=settings.embeddings_provider,
        reranker=_effective_reranker(),
        max_upload_bytes=settings.knowledge_max_upload_bytes,
        supported_extensions=sorted(ALLOWED_EXTENSIONS),
    )
