"""Layered FastAPI dependencies.

The package splits dependency factories by architectural layer:

- ``auth``      — security (API key enforcement);
- ``storage``   — infrastructure (DB session, file, object and vector stores);
- ``retrieval`` — RAG pipeline (LLM client, hybrid retrieval, reranking);
- ``services``  — application services built on top of the other layers.

The public import surface is unchanged: ``from app.api.deps import <Dep>``.
"""

from app.api.deps.auth import ApiKeyDep, require_api_key
from app.api.deps.retrieval import (
    KnowledgeRetrievalServiceDep,
    LLMClientDep,
    get_llm_client,
    get_retrieval_service,
)
from app.api.deps.services import (
    EvaluationRunner,
    EvaluationRunnerDep,
    EvaluationServiceDep,
    KnowledgeDocumentServiceDep,
    RagServiceDep,
    get_evaluation_runner,
    get_evaluation_service,
    get_knowledge_document_service,
    get_rag_service,
)
from app.api.deps.storage import (
    KnowledgeStorageDep,
    S3StorageDep,
    SessionDep,
    VectorIndexServiceDep,
    get_knowledge_storage,
    get_s3_storage,
    get_vector_index_service,
)
from app.core.config import settings

__all__ = [
    "ApiKeyDep",
    "EvaluationRunner",
    "EvaluationRunnerDep",
    "EvaluationServiceDep",
    "KnowledgeDocumentServiceDep",
    "KnowledgeRetrievalServiceDep",
    "KnowledgeStorageDep",
    "LLMClientDep",
    "RagServiceDep",
    "S3StorageDep",
    "SessionDep",
    "VectorIndexServiceDep",
    "get_evaluation_runner",
    "get_evaluation_service",
    "get_knowledge_storage",
    "get_knowledge_document_service",
    "get_llm_client",
    "get_retrieval_service",
    "get_rag_service",
    "get_s3_storage",
    "get_vector_index_service",
    "require_api_key",
    "settings",
]
