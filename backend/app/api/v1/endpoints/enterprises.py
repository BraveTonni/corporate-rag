"""Enterprise directory endpoints."""

from fastapi import APIRouter

from app.api.deps import KnowledgeDocumentServiceDep
from app.schemas.knowledge import (
    KnowledgeEnterpriseListResponse,
    KnowledgeEnterpriseRead,
)

router = APIRouter(prefix="/enterprises", tags=["enterprises"])


@router.get(
    "",
    response_model=KnowledgeEnterpriseListResponse,
    summary="List enterprises that own knowledge base documents",
)
async def list_enterprises(
    service: KnowledgeDocumentServiceDep,
) -> KnowledgeEnterpriseListResponse:
    aggregates = await service.list_enterprises()
    items = [
        KnowledgeEnterpriseRead(
            id=aggregate.enterprise_id,
            document_count=aggregate.document_count,
            chunk_count=aggregate.chunk_count,
            processed_documents=aggregate.processed_documents,
            last_updated_at=aggregate.last_updated_at,
        )
        for aggregate in aggregates
    ]
    return KnowledgeEnterpriseListResponse(items=items, total=len(items))
