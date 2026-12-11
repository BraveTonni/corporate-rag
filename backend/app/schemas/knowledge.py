"""Pydantic contracts for the knowledge base and RAG API."""

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.knowledge import KnowledgeDocumentStatus

MAX_DOCUMENT_ID = 2_147_483_647

EnterpriseId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=64,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_-]*$",
    ),
]

DocumentId = Annotated[int, Field(ge=1, le=MAX_DOCUMENT_ID)]


class KnowledgeDocumentRead(BaseModel):
    """Public representation of an indexed document."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    enterprise_id: str
    title: str
    source_filename: str
    status: KnowledgeDocumentStatus
    chunk_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class KnowledgeDocumentListResponse(BaseModel):
    """Paginated document list."""

    items: list[KnowledgeDocumentRead]
    total: int
    offset: int
    limit: int


class KnowledgeDocumentUploadResponse(BaseModel):
    """Result of a document upload."""

    document: KnowledgeDocumentRead


class KnowledgeSyncResponse(BaseModel):
    """Result of registering files from knowledge/external."""

    created: list[KnowledgeDocumentRead]
    skipped: int


class KnowledgeProcessPendingResponse(BaseModel):
    """Documents scheduled for MinerU processing."""

    scheduled: list[KnowledgeDocumentRead]


class KnowledgeSearchRequest(BaseModel):
    """Query and optional scope for fragment retrieval."""

    query: str = Field(min_length=1, max_length=2000)
    top_k: int | None = Field(default=None, ge=1, le=30)
    document_ids: list[DocumentId] | None = Field(default=None, max_length=50)


class KnowledgeSearchResult(BaseModel):
    """A relevant fragment with document metadata."""

    enterprise_id: str
    document_id: int
    document_title: str
    chunk_id: int
    chunk_index: int
    page: int | None
    section: str | None
    score: float
    content: str


class KnowledgeSearchResponse(BaseModel):
    """Search results scoped to one enterprise."""

    enterprise_id: str
    query: str
    total: int
    documents_used: int
    results: list[KnowledgeSearchResult]


class KnowledgeAskRequest(BaseModel):
    """Question for the grounded RAG endpoint."""

    question: str = Field(min_length=1, max_length=4000)
    top_k: int | None = Field(default=None, ge=1, le=30)
    document_ids: list[DocumentId] | None = Field(default=None, max_length=50)


class KnowledgeSource(BaseModel):
    """A fragment passed to the LLM and returned as a citation source."""

    enterprise_id: str
    document_id: int
    document_title: str
    chunk_index: int
    page: int | None
    score: float
    excerpt: str


class KnowledgeAnswerResponse(BaseModel):
    """Grounded answer with sources or an explicit insufficient-information refusal."""

    enterprise_id: str
    question: str
    answer: str
    insufficient: bool
    model: str | None
    documents_used: int
    retrieved_chunks: int
    sources: list[KnowledgeSource]


class KnowledgeChunkRead(BaseModel):
    """One searchable fragment of a document."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    chunk_index: int
    page: int | None
    section: str | None
    content: str
    created_at: datetime


class KnowledgeChunkListResponse(BaseModel):
    """Paginated chunk list for one document."""

    document: KnowledgeDocumentRead
    items: list[KnowledgeChunkRead]
    total: int
    offset: int
    limit: int


class KnowledgeStatsResponse(BaseModel):
    """Aggregate knowledge base counters for one scope."""

    enterprise_id: str
    documents: int
    uploaded_documents: int
    processing_documents: int
    processed_documents: int
    failed_documents: int
    chunks: int


class KnowledgeEnterpriseRead(BaseModel):
    """One enterprise discovered in the knowledge base."""

    id: str
    document_count: int
    chunk_count: int
    processed_documents: int
    last_updated_at: datetime | None


class KnowledgeEnterpriseListResponse(BaseModel):
    """Enterprises that currently have documents."""

    items: list[KnowledgeEnterpriseRead]
    total: int


class KnowledgeImportProcessedRequest(BaseModel):
    """Optional subset of source files to import from pre-computed MinerU output."""

    filenames: list[str] | None = Field(default=None, max_length=10_000)


class KnowledgeImportProcessedResponse(BaseModel):
    """Result of importing pre-computed MinerU results."""

    created: list[KnowledgeDocumentRead]
    skipped: int


class VectorIndexRebuildResponse(BaseModel):
    """Outcome of re-embedding the scope into the vector index."""

    indexed: int
    collection: str
