"""Database access for knowledge documents and chunks."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import case, delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument


@dataclass(frozen=True)
class EnterpriseAggregate:
    """Per-enterprise counters used by the enterprise directory."""

    enterprise_id: str
    document_count: int
    chunk_count: int
    processed_documents: int
    last_updated_at: datetime | None


@dataclass(frozen=True)
class KnowledgeCounters:
    """Aggregate knowledge base counters for one scope."""

    documents: int
    uploaded_documents: int
    processing_documents: int
    processed_documents: int
    failed_documents: int
    chunks: int


class KnowledgeRepository:
    """All SQLAlchemy operations for the knowledge base."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_document(
        self,
        enterprise_id: str | None,
        document_id: int,
    ) -> KnowledgeDocument | None:
        statement = select(KnowledgeDocument).where(KnowledgeDocument.id == document_id)
        if enterprise_id is not None:
            statement = statement.where(KnowledgeDocument.enterprise_id == enterprise_id)
        return await self._session.scalar(statement)

    async def get_document_by_hash(
        self,
        enterprise_id: str,
        content_hash: str,
    ) -> KnowledgeDocument | None:
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.enterprise_id == enterprise_id,
            KnowledgeDocument.content_hash == content_hash,
        )
        return await self._session.scalar(statement)

    async def get_document_by_source(
        self,
        enterprise_id: str,
        source_path: str,
    ) -> KnowledgeDocument | None:
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.enterprise_id == enterprise_id,
            KnowledgeDocument.source_path == source_path,
        )
        return await self._session.scalar(statement)

    async def list_documents(
        self,
        enterprise_id: str | None,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[KnowledgeDocument], int]:
        filters = (
            () if enterprise_id is None else (KnowledgeDocument.enterprise_id == enterprise_id,)
        )
        total = await self._session.scalar(
            select(func.count()).select_from(KnowledgeDocument).where(*filters)
        )
        statement = (
            select(KnowledgeDocument)
            .where(*filters)
            .order_by(KnowledgeDocument.id.desc())
            .offset(offset)
            .limit(limit)
        )
        documents = (await self._session.scalars(statement)).all()
        return documents, int(total or 0)

    async def list_documents_by_status(
        self,
        enterprise_id: str | None,
        status: str,
        limit: int = 20,
    ) -> Sequence[KnowledgeDocument]:
        filters = [KnowledgeDocument.status == status]
        if enterprise_id is not None:
            filters.append(KnowledgeDocument.enterprise_id == enterprise_id)
        statement = (
            select(KnowledgeDocument).where(*filters).order_by(KnowledgeDocument.id).limit(limit)
        )
        return (await self._session.scalars(statement)).all()

    async def add_document(self, document: KnowledgeDocument) -> KnowledgeDocument:
        self._session.add(document)
        await self._session.flush()
        return document

    async def delete_document(self, document: KnowledgeDocument) -> None:
        await self._session.delete(document)

    async def list_chunks(
        self,
        enterprise_id: str | None,
        document_ids: Sequence[int] | None = None,
    ) -> Sequence[KnowledgeChunk]:
        if document_ids is not None and not document_ids:
            return []

        statement = (
            select(KnowledgeChunk)
            .options(selectinload(KnowledgeChunk.document))
            .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
        )
        if enterprise_id is not None:
            statement = statement.where(KnowledgeChunk.enterprise_id == enterprise_id)
        if document_ids is not None:
            statement = statement.where(KnowledgeChunk.document_id.in_(document_ids))

        return (await self._session.scalars(statement)).all()

    async def list_document_chunks(
        self,
        enterprise_id: str | None,
        document_id: int,
        offset: int = 0,
        limit: int = 100,
    ) -> tuple[Sequence[KnowledgeChunk], int]:
        filters = [KnowledgeChunk.document_id == document_id]
        if enterprise_id is not None:
            filters.append(KnowledgeChunk.enterprise_id == enterprise_id)

        total = await self._session.scalar(
            select(func.count()).select_from(KnowledgeChunk).where(*filters)
        )
        statement = (
            select(KnowledgeChunk)
            .where(*filters)
            .order_by(KnowledgeChunk.chunk_index)
            .offset(offset)
            .limit(limit)
        )
        chunks = (await self._session.scalars(statement)).all()
        return chunks, int(total or 0)

    async def get_chunks_by_ids(
        self,
        chunk_ids: Sequence[int],
    ) -> Sequence[KnowledgeChunk]:
        """Return chunks by primary keys, preserving no particular order."""
        if not chunk_ids:
            return []
        statement = select(KnowledgeChunk).where(KnowledgeChunk.id.in_(chunk_ids))
        return (await self._session.scalars(statement)).all()

    async def replace_chunks(
        self,
        document: KnowledgeDocument,
        chunks: Sequence[KnowledgeChunk],
    ) -> None:
        await self._session.execute(
            delete(KnowledgeChunk).where(KnowledgeChunk.document_id == document.id)
        )
        self._session.add_all(chunks)
        await self._session.flush()

    async def count_chunks(self, enterprise_id: str, document_id: int) -> int:
        total = await self._session.scalar(
            select(func.count())
            .select_from(KnowledgeChunk)
            .where(
                KnowledgeChunk.enterprise_id == enterprise_id,
                KnowledgeChunk.document_id == document_id,
            )
        )
        return int(total or 0)

    async def list_enterprises(self) -> Sequence[EnterpriseAggregate]:
        statement = (
            select(
                KnowledgeDocument.enterprise_id,
                func.count(KnowledgeDocument.id),
                func.coalesce(func.sum(KnowledgeDocument.chunk_count), 0),
                func.coalesce(
                    func.sum(
                        case(
                            (KnowledgeDocument.status == "processed", 1),
                            else_=0,
                        )
                    ),
                    0,
                ),
                func.max(KnowledgeDocument.updated_at),
            )
            .group_by(KnowledgeDocument.enterprise_id)
            .order_by(KnowledgeDocument.enterprise_id)
        )
        rows = (await self._session.execute(statement)).all()
        return [
            EnterpriseAggregate(
                enterprise_id=str(row[0]),
                document_count=int(row[1] or 0),
                chunk_count=int(row[2] or 0),
                processed_documents=int(row[3] or 0),
                last_updated_at=row[4],
            )
            for row in rows
        ]

    async def knowledge_counters(self, enterprise_id: str | None) -> KnowledgeCounters:
        document_filters = (
            () if enterprise_id is None else (KnowledgeDocument.enterprise_id == enterprise_id,)
        )
        status_rows = (
            await self._session.execute(
                select(KnowledgeDocument.status, func.count())
                .where(*document_filters)
                .group_by(KnowledgeDocument.status)
            )
        ).all()
        by_status = {str(status): int(count or 0) for status, count in status_rows}

        chunk_filters = (
            () if enterprise_id is None else (KnowledgeChunk.enterprise_id == enterprise_id,)
        )
        chunks = await self._session.scalar(
            select(func.count()).select_from(KnowledgeChunk).where(*chunk_filters)
        )
        return KnowledgeCounters(
            documents=sum(by_status.values()),
            uploaded_documents=by_status.get("uploaded", 0),
            processing_documents=by_status.get("processing", 0),
            processed_documents=by_status.get("processed", 0),
            failed_documents=by_status.get("failed", 0),
            chunks=int(chunks or 0),
        )
