"""Document lifecycle and MinerU ingestion services."""

import asyncio
import hashlib
import logging
import mimetypes
from collections.abc import Sequence
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import (
    BadRequestError,
    ConflictError,
    NotFoundError,
    UpstreamServiceError,
)
from app.core.scope import is_group_scope
from app.integrations.embeddings import EmbeddingError
from app.integrations.mineru import MinerUClient, MinerUError
from app.integrations.qdrant import QdrantError
from app.integrations.s3 import S3ObjectStorage, S3StorageError
from app.knowledge.chunking import chunk_blocks
from app.knowledge.parser import (
    TEXT_EXTENSIONS,
    DocumentParseError,
    extract_blocks,
    extract_text_blocks,
)
from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentStatus,
)
from app.repositories.knowledge import EnterpriseAggregate, KnowledgeCounters, KnowledgeRepository
from app.services.vector_index import VectorIndexService

logger = logging.getLogger(__name__)


class KnowledgeProcessingError(Exception):
    """Raised when a document could not be prepared for retrieval."""


async def index_chunks_safely(
    vector_index: VectorIndexService | None,
    chunks: Sequence[KnowledgeChunk],
) -> None:
    """Best-effort vector indexing; ingestion must not fail on index errors."""
    if vector_index is None:
        return
    try:
        await vector_index.index_chunks(chunks)
    except (EmbeddingError, QdrantError) as exc:
        logger.warning("Vector indexing failed: %s", exc)


class KnowledgeDocumentService:
    """Upload, registration and lifecycle of knowledge documents."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        session: AsyncSession,
        storage: KnowledgeStorage,
        s3: S3ObjectStorage | None = None,
        vector_index: VectorIndexService | None = None,
        chunk_size: int = 1200,
        chunk_overlap: int = 200,
    ) -> None:
        self._repository = repository
        self._session = session
        self._storage = storage
        self._s3 = s3
        self._vector_index = vector_index
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap

    async def rebuild_vector_index(self, enterprise_id: str) -> tuple[int, str]:
        """Re-embed every chunk of the scope into the vector index."""
        if self._vector_index is None:
            raise ConflictError("Vector search is disabled by configuration")
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        chunks = await self._repository.list_chunks(scope)
        try:
            indexed = await self._vector_index.index_chunks(chunks)
        except (EmbeddingError, QdrantError) as exc:
            raise UpstreamServiceError(f"Vector index rebuild failed: {exc}") from exc
        return indexed, self._vector_index.collection

    async def create_from_upload(
        self,
        enterprise_id: str,
        filename: str,
        content: bytes,
        title: str | None = None,
    ) -> KnowledgeDocument:
        if not content:
            raise BadRequestError("Uploaded document is empty")

        source_filename = Path(filename).name
        content_hash = hashlib.sha256(content).hexdigest()
        if await self._repository.get_document_by_hash(enterprise_id, content_hash):
            raise ConflictError("Document with the same content already exists")

        try:
            source_path = await asyncio.to_thread(
                self._storage.save_source,
                enterprise_id,
                source_filename,
                content,
            )
        except ValueError as exc:
            raise BadRequestError(str(exc)) from exc

        if self._s3 is not None:
            try:
                await asyncio.to_thread(
                    self._s3.put_object,
                    source_path,
                    content,
                    _content_type(source_filename),
                )
            except S3StorageError as exc:
                raise UpstreamServiceError("Object storage is unavailable") from exc

        document = KnowledgeDocument(
            enterprise_id=enterprise_id,
            title=(title or Path(source_filename).stem).strip() or Path(source_filename).stem,
            source_filename=source_filename,
            source_path=source_path,
            content_hash=content_hash,
            status=KnowledgeDocumentStatus.UPLOADED.value,
        )
        await self._repository.add_document(document)
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def sync_from_external(self, enterprise_id: str) -> tuple[list[KnowledgeDocument], int]:
        """Register files already present in knowledge/external for one enterprise."""
        created: list[KnowledgeDocument] = []
        skipped = 0

        for path in self._storage.iter_source_files():
            # Sync only the legacy flat inbox. Files uploaded through the API are
            # already registered and may belong to another enterprise.
            if path.parent != self._storage.external_dir:
                continue
            try:
                content = await asyncio.to_thread(path.read_bytes)
            except OSError:
                skipped += 1
                continue

            content_hash = hashlib.sha256(content).hexdigest()
            if await self._repository.get_document_by_hash(enterprise_id, content_hash):
                skipped += 1
                continue

            source_path = path.relative_to(self._storage.base_dir).as_posix()
            if self._s3 is not None:
                try:
                    await asyncio.to_thread(
                        self._s3.put_object,
                        source_path,
                        content,
                        _content_type(path.name),
                    )
                except S3StorageError:
                    logger.warning("Could not mirror %s to object storage", source_path)

            document = KnowledgeDocument(
                enterprise_id=enterprise_id,
                title=path.stem,
                source_filename=path.name,
                source_path=source_path,
                content_hash=content_hash,
                status=KnowledgeDocumentStatus.UPLOADED.value,
            )
            self._session.add(document)
            try:
                await self._session.commit()
            except Exception:
                await self._session.rollback()
                skipped += 1
                continue

            await self._session.refresh(document)
            created.append(document)

        return created, skipped

    async def list_documents(
        self,
        enterprise_id: str,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[KnowledgeDocument], int]:
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        return await self._repository.list_documents(scope, offset=offset, limit=limit)

    async def get_document(self, enterprise_id: str, document_id: int) -> KnowledgeDocument:
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        document = await self._repository.get_document(scope, document_id)
        if document is None:
            raise NotFoundError(f"Knowledge document with id={document_id} not found")
        return document

    async def list_chunks(
        self,
        enterprise_id: str,
        document_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[KnowledgeDocument, Sequence[KnowledgeChunk], int]:
        document = await self.get_document(enterprise_id, document_id)
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        chunks, total = await self._repository.list_document_chunks(
            scope,
            document_id,
            offset=offset,
            limit=limit,
        )
        return document, chunks, total

    async def stats(self, enterprise_id: str) -> KnowledgeCounters:
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        return await self._repository.knowledge_counters(scope)

    async def list_enterprises(self) -> Sequence[EnterpriseAggregate]:
        return await self._repository.list_enterprises()

    async def import_processed(
        self,
        enterprise_id: str,
        filenames: Sequence[str] | None = None,
    ) -> tuple[list[KnowledgeDocument], int]:
        """Register source files whose MinerU output already exists on disk."""
        created: list[KnowledgeDocument] = []
        skipped = 0
        selected = set(filenames) if filenames is not None else None

        for path in self._storage.iter_source_files():
            if path.parent != self._storage.external_dir:
                continue
            if selected is not None and path.name not in selected:
                continue
            processed_dir = self._storage.preprocessed_dir_for(path.name)
            if processed_dir is None:
                skipped += 1
                continue
            try:
                content = await asyncio.to_thread(path.read_bytes)
            except OSError:
                skipped += 1
                continue

            content_hash = hashlib.sha256(content).hexdigest()
            if await self._repository.get_document_by_hash(enterprise_id, content_hash):
                skipped += 1
                continue

            try:
                blocks = await asyncio.to_thread(extract_blocks, processed_dir)
            except DocumentParseError:
                skipped += 1
                continue
            chunks = chunk_blocks(
                blocks,
                max_chars=self._chunk_size,
                overlap=self._chunk_overlap,
            )
            if not chunks:
                skipped += 1
                continue

            document = KnowledgeDocument(
                enterprise_id=enterprise_id,
                title=path.stem,
                source_filename=path.name,
                source_path=path.relative_to(self._storage.base_dir).as_posix(),
                content_hash=content_hash,
                status=KnowledgeDocumentStatus.PROCESSED.value,
                chunk_count=len(chunks),
                processed_path=processed_dir.relative_to(self._storage.base_dir).as_posix(),
            )
            await self._repository.add_document(document)
            document_chunks = [
                KnowledgeChunk(
                    enterprise_id=enterprise_id,
                    document_id=document.id,
                    chunk_index=index,
                    page=chunk.page,
                    section=chunk.section,
                    content=chunk.content,
                )
                for index, chunk in enumerate(chunks)
            ]
            await self._repository.replace_chunks(document, document_chunks)
            try:
                await self._session.commit()
            except Exception:
                await self._session.rollback()
                skipped += 1
                continue
            await self._session.refresh(document)
            await index_chunks_safely(self._vector_index, document_chunks)
            created.append(document)

        return created, skipped

    async def mark_processing(self, enterprise_id: str, document_id: int) -> KnowledgeDocument:
        document = await self.get_document(enterprise_id, document_id)
        if document.status == KnowledgeDocumentStatus.PROCESSING.value:
            raise ConflictError("Document is already being processed")
        if document.status == KnowledgeDocumentStatus.PROCESSED.value:
            raise ConflictError("Document is already processed")

        document.status = KnowledgeDocumentStatus.PROCESSING.value
        document.error_message = None
        await self._session.commit()
        await self._session.refresh(document)
        return document

    async def reprocess(self, enterprise_id: str, document_id: int) -> KnowledgeDocument:
        """Reset a processed or failed document and schedule it for re-indexing."""
        document = await self.get_document(enterprise_id, document_id)
        if document.status == KnowledgeDocumentStatus.PROCESSING.value:
            raise ConflictError("Document is already being processed")
        document.status = KnowledgeDocumentStatus.UPLOADED.value
        document.error_message = None
        document.chunk_count = 0
        await self._session.commit()
        await self._session.refresh(document)
        return await self.mark_processing(enterprise_id, document_id)

    async def list_pending(
        self,
        enterprise_id: str,
        limit: int = 20,
    ) -> Sequence[KnowledgeDocument]:
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        return await self._repository.list_documents_by_status(
            scope,
            KnowledgeDocumentStatus.UPLOADED.value,
            limit=limit,
        )

    async def delete_document(self, enterprise_id: str, document_id: int) -> None:
        document = await self.get_document(enterprise_id, document_id)
        await self._repository.delete_document(document)
        await self._session.commit()
        try:
            self._storage.delete_processed(document_id)
        except OSError:
            logger.warning("Could not delete processed files for document %s", document_id)
        if self._s3 is not None:
            try:
                await asyncio.to_thread(
                    self._s3.delete_prefix,
                    f"processed/{document_id}/",
                )
            except S3StorageError:
                logger.warning(
                    "Could not delete object storage artifacts for document %s", document_id
                )
        if self._vector_index is not None:
            try:
                await self._vector_index.delete_document(document_id)
            except (EmbeddingError, QdrantError) as exc:
                logger.warning("Could not delete vectors for document %s: %s", document_id, exc)


def _content_type(filename: str) -> str:
    guessed, _ = mimetypes.guess_type(filename)
    return guessed or "application/octet-stream"


class KnowledgeIngestionService:
    """Run MinerU and replace a document's searchable chunks atomically."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        session: AsyncSession,
        storage: KnowledgeStorage,
        mineru_client: MinerUClient | None,
        chunk_size: int = 1200,
        chunk_overlap: int = 200,
        s3: S3ObjectStorage | None = None,
        vector_index: VectorIndexService | None = None,
    ) -> None:
        self._repository = repository
        self._session = session
        self._storage = storage
        self._mineru_client = mineru_client
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._s3 = s3
        self._vector_index = vector_index

    async def process_document(
        self,
        enterprise_id: str,
        document_id: int,
    ) -> KnowledgeDocument:
        scope = None if is_group_scope(enterprise_id) else enterprise_id
        document = await self._repository.get_document(scope, document_id)
        if document is None:
            raise NotFoundError(f"Knowledge document with id={document_id} not found")
        if document.status == KnowledgeDocumentStatus.PROCESSED.value:
            return document

        owner_id = document.enterprise_id
        document.status = KnowledgeDocumentStatus.PROCESSING.value
        document.error_message = None
        await self._session.commit()
        await self._session.refresh(document)

        try:
            source_path = self._storage.resolve_external(document.source_path)
            try:
                content = await asyncio.to_thread(source_path.read_bytes)
            except FileNotFoundError:
                if self._s3 is None:
                    raise
                content = await asyncio.to_thread(self._s3.get_object, document.source_path)
                await asyncio.to_thread(
                    self._storage.restore_source,
                    document.source_path,
                    content,
                )
            if source_path.suffix.lower() in TEXT_EXTENSIONS:
                blocks = await asyncio.to_thread(
                    extract_text_blocks,
                    document.source_filename,
                    content,
                )
                processed_dir = None
                archive = None
            else:
                preprocessed = self._storage.preprocessed_dir_for(document.source_filename)
                if preprocessed is not None:
                    blocks = await asyncio.to_thread(extract_blocks, preprocessed)
                    processed_dir = preprocessed
                    archive = None
                else:
                    if self._mineru_client is None:
                        raise KnowledgeProcessingError(
                            "MinerU is not configured: PDF and Office documents cannot be processed"
                        )
                    archive = await self._mineru_client.parse_document(
                        document.source_filename,
                        content,
                    )
                    processed_dir = await asyncio.to_thread(
                        self._storage.extract_zip,
                        document.id,
                        archive,
                    )
                    blocks = await asyncio.to_thread(extract_blocks, processed_dir)
            chunks = chunk_blocks(
                blocks,
                max_chars=self._chunk_size,
                overlap=self._chunk_overlap,
            )
            if not chunks:  # pragma: no cover - parser never returns contentless blocks.
                raise DocumentParseError("MinerU returned no searchable text")

            await self._repository.replace_chunks(
                document,
                document_chunks := [
                    KnowledgeChunk(
                        enterprise_id=owner_id,
                        document_id=document.id,
                        chunk_index=index,
                        page=chunk.page,
                        section=chunk.section,
                        content=chunk.content,
                    )
                    for index, chunk in enumerate(chunks)
                ],
            )
            document.status = KnowledgeDocumentStatus.PROCESSED.value
            document.chunk_count = len(chunks)
            document.processed_path = (
                processed_dir.relative_to(self._storage.base_dir).as_posix()
                if processed_dir is not None
                else None
            )
            document.error_message = None
            await self._session.commit()
            await self._session.refresh(document)
            await index_chunks_safely(self._vector_index, document_chunks)
            if self._s3 is not None and archive is not None:
                try:
                    await asyncio.to_thread(
                        self._s3.put_object,
                        f"processed/{document.id}/mineru.zip",
                        archive,
                        "application/zip",
                    )
                except S3StorageError:
                    logger.warning(
                        "Could not mirror processed archive for document %s",
                        document.id,
                    )
            return document
        except Exception as exc:
            await self._session.rollback()
            public_error = self._public_error(exc)
            document = await self._repository.get_document(scope, document_id)
            if document is not None:
                document.status = KnowledgeDocumentStatus.FAILED.value
                document.error_message = public_error
                document.chunk_count = 0
                await self._session.commit()
            logger.exception("Knowledge processing failed for document %s", document_id)
            raise KnowledgeProcessingError(public_error) from exc

    @staticmethod
    def _public_error(exc: Exception) -> str:
        if isinstance(exc, (DocumentParseError, MinerUError, KnowledgeProcessingError)):
            return str(exc)
        return "Не удалось обработать документ"
