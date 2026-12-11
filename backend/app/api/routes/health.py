"""Health check endpoint."""

from fastapi import APIRouter

from app.core.config import settings
from app.knowledge.storage import ALLOWED_EXTENSIONS
from app.schemas.health import HealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", response_model=HealthResponse, summary="Liveness probe and capabilities")
async def health() -> HealthResponse:
    return HealthResponse(
        app=settings.app_name,
        version=settings.app_version,
        llm_configured=bool(settings.llm_base_url and settings.llm_model),
        mineru_configured=bool(settings.mineru_api_url),
        max_upload_bytes=settings.knowledge_max_upload_bytes,
        supported_extensions=sorted(ALLOWED_EXTENSIONS),
    )
