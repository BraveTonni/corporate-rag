"""Knowledge base document management and RAG endpoints."""

import json
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, File, Form, Path, Query, UploadFile, status
from fastapi.responses import StreamingResponse

from app.api.deps import (
    KnowledgeDocumentServiceDep,
    KnowledgeRetrievalServiceDep,
    RagServiceDep,
)
from app.core.config import settings
from app.core.exceptions import AppError, ConflictError, PayloadTooLargeError
from app.models.knowledge import KnowledgeDocument
from app.schemas.knowledge import (
    MAX_DOCUMENT_ID,
    EnterpriseId,
    KnowledgeAnswerResponse,
    KnowledgeAskRequest,
    KnowledgeChunkListResponse,
    KnowledgeChunkRead,
    KnowledgeDocumentListResponse,
    KnowledgeDocumentRead,
    KnowledgeDocumentUploadResponse,
    KnowledgeImportProcessedRequest,
    KnowledgeImportProcessedResponse,
    KnowledgeProcessPendingResponse,
    KnowledgeSearchRequest,
    KnowledgeSearchResponse,
    KnowledgeSearchResult,
    KnowledgeSource,
    KnowledgeStatsResponse,
    KnowledgeSyncResponse,
    VectorIndexRebuildResponse,
)
from app.services.knowledge_jobs import process_document_job

router = APIRouter(
    prefix="/enterprises/{enterprise_id}/knowledge",
    tags=["knowledge"],
)

DocumentIdPath = Annotated[int, Path(ge=1, le=MAX_DOCUMENT_ID)]


def _document_read(document: KnowledgeDocument) -> KnowledgeDocumentRead:
    return KnowledgeDocumentRead.model_validate(document)


def _sse(event: str, data: dict[str, object]) -> str:
    """Serialize one Server-Sent Event frame."""
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.post(
    "/documents",
    response_model=KnowledgeDocumentUploadResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a document to the enterprise knowledge base",
)
async def upload_document(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
    file: Annotated[UploadFile, File(description="PDF, DOCX, XLSX, PPTX, HTML, MD or TXT")],
    title: Annotated[str | None, Form(max_length=500)] = None,
) -> KnowledgeDocumentUploadResponse:
    content = await file.read(settings.knowledge_max_upload_bytes + 1)
    await file.close()
    if len(content) > settings.knowledge_max_upload_bytes:
        raise PayloadTooLargeError("Uploaded document is too large")

    document = await service.create_from_upload(
        enterprise_id=enterprise_id,
        filename=file.filename or "document",
        content=content,
        title=title,
    )
    return KnowledgeDocumentUploadResponse(document=_document_read(document))


@router.get(
    "/documents",
    response_model=KnowledgeDocumentListResponse,
    summary="List documents of one enterprise",
)
async def list_documents(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> KnowledgeDocumentListResponse:
    documents, total = await service.list_documents(enterprise_id, offset=offset, limit=limit)
    return KnowledgeDocumentListResponse(
        items=[_document_read(document) for document in documents],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.get(
    "/stats",
    response_model=KnowledgeStatsResponse,
    summary="Aggregate knowledge base counters for one scope",
)
async def knowledge_stats(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
) -> KnowledgeStatsResponse:
    counters = await service.stats(enterprise_id)
    return KnowledgeStatsResponse(
        enterprise_id=enterprise_id,
        documents=counters.documents,
        uploaded_documents=counters.uploaded_documents,
        processing_documents=counters.processing_documents,
        processed_documents=counters.processed_documents,
        failed_documents=counters.failed_documents,
        chunks=counters.chunks,
    )


@router.post(
    "/documents/sync",
    response_model=KnowledgeSyncResponse,
    summary="Register files already present in knowledge/external",
)
async def sync_documents(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
) -> KnowledgeSyncResponse:
    created, skipped = await service.sync_from_external(enterprise_id)
    return KnowledgeSyncResponse(
        created=[_document_read(document) for document in created],
        skipped=skipped,
    )


@router.post(
    "/documents/import-processed",
    response_model=KnowledgeImportProcessedResponse,
    summary="Register documents whose MinerU output already exists on disk",
)
async def import_processed_documents(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
    payload: KnowledgeImportProcessedRequest | None = None,
) -> KnowledgeImportProcessedResponse:
    created, skipped = await service.import_processed(
        enterprise_id,
        payload.filenames if payload is not None else None,
    )
    return KnowledgeImportProcessedResponse(
        created=[_document_read(document) for document in created],
        skipped=skipped,
    )


@router.post(
    "/documents/process-pending",
    response_model=KnowledgeProcessPendingResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Schedule uploaded documents for MinerU processing",
)
async def process_pending_documents(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
    background_tasks: BackgroundTasks,
    limit: Annotated[int, Query(ge=1, le=20)] = 5,
) -> KnowledgeProcessPendingResponse:
    pending = await service.list_pending(enterprise_id, limit=limit)
    scheduled: list[KnowledgeDocument] = []
    for document in pending:
        try:
            marked = await service.mark_processing(enterprise_id, document.id)
        except ConflictError:
            continue
        background_tasks.add_task(process_document_job, document.id, enterprise_id)
        scheduled.append(marked)

    return KnowledgeProcessPendingResponse(
        scheduled=[_document_read(document) for document in scheduled]
    )


@router.get(
    "/documents/{document_id}",
    response_model=KnowledgeDocumentRead,
    summary="Get one knowledge document",
)
async def get_document(
    enterprise_id: EnterpriseId,
    document_id: DocumentIdPath,
    service: KnowledgeDocumentServiceDep,
) -> KnowledgeDocumentRead:
    document = await service.get_document(enterprise_id, document_id)
    return _document_read(document)


@router.get(
    "/documents/{document_id}/chunks",
    response_model=KnowledgeChunkListResponse,
    summary="Paginated fragments of one document",
)
async def list_document_chunks(
    enterprise_id: EnterpriseId,
    document_id: DocumentIdPath,
    service: KnowledgeDocumentServiceDep,
    offset: Annotated[int, Query(ge=0, le=10_000_000)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 100,
) -> KnowledgeChunkListResponse:
    document, chunks, total = await service.list_chunks(
        enterprise_id,
        document_id,
        offset=offset,
        limit=limit,
    )
    return KnowledgeChunkListResponse(
        document=_document_read(document),
        items=[KnowledgeChunkRead.model_validate(chunk) for chunk in chunks],
        total=total,
        offset=offset,
        limit=limit,
    )


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a document from the knowledge base",
)
async def delete_document(
    enterprise_id: EnterpriseId,
    document_id: DocumentIdPath,
    service: KnowledgeDocumentServiceDep,
) -> None:
    await service.delete_document(enterprise_id, document_id)


@router.post(
    "/documents/{document_id}/process",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Process a document with MinerU in the background",
)
async def process_document(
    enterprise_id: EnterpriseId,
    document_id: DocumentIdPath,
    service: KnowledgeDocumentServiceDep,
    background_tasks: BackgroundTasks,
) -> KnowledgeDocumentRead:
    document = await service.mark_processing(enterprise_id, document_id)
    background_tasks.add_task(process_document_job, document_id, enterprise_id)
    return _document_read(document)


@router.post(
    "/documents/{document_id}/reprocess",
    response_model=KnowledgeDocumentRead,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Re-index a document in the background",
)
async def reprocess_document(
    enterprise_id: EnterpriseId,
    document_id: DocumentIdPath,
    service: KnowledgeDocumentServiceDep,
    background_tasks: BackgroundTasks,
) -> KnowledgeDocumentRead:
    document = await service.reprocess(enterprise_id, document_id)
    background_tasks.add_task(process_document_job, document_id, enterprise_id)
    return _document_read(document)


@router.post(
    "/search",
    response_model=KnowledgeSearchResponse,
    summary="Find relevant fragments in one enterprise",
)
async def search_knowledge(
    enterprise_id: EnterpriseId,
    payload: KnowledgeSearchRequest,
    retrieval: KnowledgeRetrievalServiceDep,
) -> KnowledgeSearchResponse:
    fragments = await retrieval.search(
        enterprise_id,
        payload.query,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
    )
    results = [
        KnowledgeSearchResult(
            enterprise_id=fragment.chunk.enterprise_id,
            document_id=fragment.chunk.document_id,
            document_title=(
                fragment.chunk.document.title if fragment.chunk.document else "Без названия"
            ),
            chunk_id=fragment.chunk.id,
            chunk_index=fragment.chunk.chunk_index,
            page=fragment.chunk.page,
            section=fragment.chunk.section,
            score=round(fragment.score, 6),
            content=fragment.chunk.content,
        )
        for fragment in fragments
    ]
    return KnowledgeSearchResponse(
        enterprise_id=enterprise_id,
        query=payload.query,
        total=len(results),
        documents_used=len({result.document_id for result in results}),
        results=results,
    )


@router.post(
    "/ask",
    response_model=KnowledgeAnswerResponse,
    summary="Answer a question using several documents",
)
async def ask_knowledge(
    enterprise_id: EnterpriseId,
    payload: KnowledgeAskRequest,
    rag: RagServiceDep,
) -> KnowledgeAnswerResponse:
    result = await rag.ask(
        enterprise_id,
        payload.question,
        top_k=payload.top_k,
        document_ids=payload.document_ids,
    )
    return KnowledgeAnswerResponse(
        enterprise_id=enterprise_id,
        question=payload.question,
        answer=result.answer,
        insufficient=result.insufficient,
        model=result.model,
        documents_used=result.documents_used,
        retrieved_chunks=result.retrieved_chunks,
        sources=[
            KnowledgeSource(
                enterprise_id=source.enterprise_id,
                document_id=source.document_id,
                document_title=source.document_title,
                chunk_index=source.chunk_index,
                page=source.page,
                score=source.score,
                excerpt=source.excerpt,
            )
            for source in result.sources
        ],
    )


@router.post(
    "/ask/stream",
    summary="Stream a grounded answer as Server-Sent Events",
    response_class=StreamingResponse,
)
async def ask_knowledge_stream(
    enterprise_id: EnterpriseId,
    payload: KnowledgeAskRequest,
    rag: RagServiceDep,
) -> StreamingResponse:
    async def events() -> AsyncIterator[str]:
        try:
            async for event, data in rag.stream(
                enterprise_id,
                payload.question,
                top_k=payload.top_k,
                document_ids=payload.document_ids,
            ):
                yield _sse(event, data)
        except AppError as exc:
            yield _sse("error", {"detail": exc.message, "code": exc.code})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post(
    "/vector-index/rebuild",
    summary="Re-embed every chunk of the scope into the vector index",
    response_model=VectorIndexRebuildResponse,
)
async def rebuild_vector_index(
    enterprise_id: EnterpriseId,
    service: KnowledgeDocumentServiceDep,
) -> VectorIndexRebuildResponse:
    indexed, collection = await service.rebuild_vector_index(enterprise_id)
    return VectorIndexRebuildResponse(indexed=indexed, collection=collection)
