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
from app.integrations.mineru import MinerUClient, MinerUError
from app.integrations.s3 import S3ObjectStorage, S3StorageError
from app.knowledge.chunking import chunk_blocks
from app.knowledge.parser import DocumentParseError, extract_blocks
from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import (
    KnowledgeChunk,
    KnowledgeDocument,
    KnowledgeDocumentStatus,
)
from app.repositories.knowledge import KnowledgeRepository

logger = logging.getLogger(__name__)


class KnowledgeProcessingError(Exception):
    """Raised when a document could not be prepared for retrieval."""


class KnowledgeDocumentService:
    """Upload, registration and lifecycle of knowledge documents."""

    def __init__(
        self,
        repository: KnowledgeRepository,
        session: AsyncSession,
        storage: KnowledgeStorage,
        s3: S3ObjectStorage | None = None,
    ) -> None:
        self._repository = repository
        self._session = session
        self._storage = storage
        self._s3 = s3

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
        return await self._repository.list_documents(enterprise_id, offset=offset, limit=limit)

    async def get_document(self, enterprise_id: str, document_id: int) -> KnowledgeDocument:
        document = await self._repository.get_document(enterprise_id, document_id)
        if document is None:
            raise NotFoundError(f"Knowledge document with id={document_id} not found")
        return document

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

    async def list_pending(
        self,
        enterprise_id: str,
        limit: int = 20,
    ) -> Sequence[KnowledgeDocument]:
        return await self._repository.list_documents_by_status(
            enterprise_id,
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
        mineru_client: MinerUClient,
        chunk_size: int = 1200,
        chunk_overlap: int = 200,
        s3: S3ObjectStorage | None = None,
    ) -> None:
        self._repository = repository
        self._session = session
        self._storage = storage
        self._mineru_client = mineru_client
        self._chunk_size = chunk_size
        self._chunk_overlap = chunk_overlap
        self._s3 = s3

    async def process_document(
        self,
        enterprise_id: str,
        document_id: int,
    ) -> KnowledgeDocument:
        document = await self._repository.get_document(enterprise_id, document_id)
        if document is None:
            raise NotFoundError(f"Knowledge document with id={document_id} not found")
        if document.status == KnowledgeDocumentStatus.PROCESSED.value:
            return document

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
                [
                    KnowledgeChunk(
                        enterprise_id=enterprise_id,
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
            document.processed_path = processed_dir.relative_to(self._storage.base_dir).as_posix()
            document.error_message = None
            await self._session.commit()
            await self._session.refresh(document)
            if self._s3 is not None:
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
            document = await self._repository.get_document(enterprise_id, document_id)
            if document is not None:
                document.status = KnowledgeDocumentStatus.FAILED.value
                document.error_message = public_error
                document.chunk_count = 0
                await self._session.commit()
            logger.exception("Knowledge processing failed for document %s", document_id)
            raise KnowledgeProcessingError(public_error) from exc

    @staticmethod
    def _public_error(exc: Exception) -> str:
        if isinstance(exc, (DocumentParseError, MinerUError)):
            return str(exc)
        return "Не удалось обработать документ"
