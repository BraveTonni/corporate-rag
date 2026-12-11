"""Infrastructure dependencies: database session, file/object/vector storage."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.session import get_session
from app.integrations.s3 import S3ObjectStorage, get_configured_s3_storage
from app.knowledge.storage import KnowledgeStorage
from app.services.vector_index import VectorIndexService, build_vector_index_service

SessionDep = Annotated[AsyncSession, Depends(get_session)]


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


def get_vector_index_service() -> VectorIndexService | None:
    """Return the vector index writer, or None when vector search is disabled."""
    return build_vector_index_service(settings)


VectorIndexServiceDep = Annotated[VectorIndexService | None, Depends(get_vector_index_service)]
