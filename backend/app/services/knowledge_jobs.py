"""Background jobs for document processing."""

import logging

from app.core.config import settings
from app.db.session import async_session_factory
from app.integrations.mineru import MinerUClient
from app.integrations.s3 import get_configured_s3_storage
from app.knowledge.storage import KnowledgeStorage
from app.repositories.knowledge import KnowledgeRepository
from app.services.knowledge import KnowledgeIngestionService
from app.services.vector_index import build_vector_index_service

logger = logging.getLogger(__name__)


async def process_document_job(document_id: int, enterprise_id: str) -> None:
    """Process one document in an isolated session and persist the final status."""
    async with async_session_factory() as session:
        repository = KnowledgeRepository(session)
        storage = KnowledgeStorage(settings.knowledge_dir)
        storage.ensure_layout()
        mineru = (
            MinerUClient(
                base_url=settings.mineru_api_url,
                api_key=settings.mineru_api_key,
                timeout=settings.mineru_timeout_seconds,
                poll_interval=settings.mineru_poll_interval_seconds,
                tier=settings.mineru_tier,
            )
            if settings.mineru_api_url
            else None
        )
        service = KnowledgeIngestionService(
            repository=repository,
            session=session,
            storage=storage,
            mineru_client=mineru,
            chunk_size=settings.knowledge_chunk_size,
            chunk_overlap=settings.knowledge_chunk_overlap,
            s3=get_configured_s3_storage(),
            vector_index=build_vector_index_service(settings),
        )
        try:
            await service.process_document(enterprise_id, document_id)
        except Exception:
            logger.exception("Background processing failed for document %s", document_id)
