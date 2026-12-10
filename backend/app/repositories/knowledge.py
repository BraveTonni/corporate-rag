"""Database access for knowledge documents and chunks."""

from collections.abc import Sequence

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument


class KnowledgeRepository:
    """All SQLAlchemy operations for the knowledge base."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_document(
        self,
        enterprise_id: str,
        document_id: int,
    ) -> KnowledgeDocument | None:
        statement = select(KnowledgeDocument).where(
            KnowledgeDocument.id == document_id,
            KnowledgeDocument.enterprise_id == enterprise_id,
        )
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
        enterprise_id: str,
        offset: int = 0,
        limit: int = 20,
    ) -> tuple[Sequence[KnowledgeDocument], int]:
        filters = (KnowledgeDocument.enterprise_id == enterprise_id,)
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
        enterprise_id: str,
        status: str,
        limit: int = 20,
    ) -> Sequence[KnowledgeDocument]:
        statement = (
            select(KnowledgeDocument)
            .where(
                KnowledgeDocument.enterprise_id == enterprise_id,
                KnowledgeDocument.status == status,
            )
            .order_by(KnowledgeDocument.id)
            .limit(limit)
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
        enterprise_id: str,
        document_ids: Sequence[int] | None = None,
    ) -> Sequence[KnowledgeChunk]:
        if document_ids is not None and not document_ids:
            return []

        statement = (
            select(KnowledgeChunk)
            .options(selectinload(KnowledgeChunk.document))
            .where(KnowledgeChunk.enterprise_id == enterprise_id)
            .order_by(KnowledgeChunk.document_id, KnowledgeChunk.chunk_index)
        )
        if document_ids is not None:
            statement = statement.where(KnowledgeChunk.document_id.in_(document_ids))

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
