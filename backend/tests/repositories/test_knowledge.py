"""Tests for SQLAlchemy knowledge repository queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentStatus
from app.repositories.knowledge import KnowledgeRepository
from tests.support import add_document_with_chunks


async def test_get_document_is_scoped_to_enterprise(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "acme", "Инструкция", ["текст"])

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        own = await repository.get_document("acme", document_id)
        foreign = await repository.get_document("beta", document_id)

    # Assert
    assert own is not None
    assert own.id == document_id
    assert foreign is None


async def test_get_document_by_hash(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Документ", ["текст"])
    async with session_factory() as session:
        stored = (await session.scalars(select(KnowledgeDocument))).one()

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        found = await repository.get_document_by_hash("acme", stored.content_hash)
        missing = await repository.get_document_by_hash("beta", stored.content_hash)

    # Assert
    assert found is not None
    assert missing is None


async def test_get_document_by_source(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Документ", ["текст"])

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        found = await repository.get_document_by_source("acme", "external/Документ.txt")
        missing = await repository.get_document_by_source("acme", "external/missing.txt")

    # Assert
    assert found is not None
    assert missing is None


async def test_list_documents_returns_total_and_paginates(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    for index in range(3):
        await add_document_with_chunks(session_factory, "acme", f"Документ {index}", [])

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        page, total = await repository.list_documents("acme", offset=1, limit=1)
        foreign, foreign_total = await repository.list_documents("beta")

    # Assert
    assert total == 3
    assert len(page) == 1
    assert foreign == []
    assert foreign_total == 0


async def test_list_documents_by_status(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Загружен",
        [],
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    await add_document_with_chunks(
        session_factory,
        "acme",
        "Готов",
        [],
        status=KnowledgeDocumentStatus.PROCESSED.value,
    )

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        uploaded = await repository.list_documents_by_status(
            "acme",
            KnowledgeDocumentStatus.UPLOADED.value,
            limit=5,
        )

    # Assert
    assert [document.title for document in uploaded] == ["Загружен"]


async def test_list_chunks_filters_by_document_ids(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    first_id = await add_document_with_chunks(session_factory, "acme", "Первый", ["a", "b"])
    second_id = await add_document_with_chunks(session_factory, "acme", "Второй", ["c"])

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        all_chunks = await repository.list_chunks("acme")
        scoped = await repository.list_chunks("acme", [second_id])
        empty = await repository.list_chunks("acme", [])

    # Assert
    assert len(all_chunks) == 3
    assert [chunk.document_id for chunk in scoped] == [second_id]
    assert empty == []
    assert scoped[0].document is not None
    assert scoped[0].document.title == "Второй"
    assert {chunk.document_id for chunk in all_chunks} == {first_id, second_id}


async def test_replace_chunks_deletes_previous_rows(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "acme", "Документ", ["старый"])
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        document = await repository.get_document("acme", document_id)
        assert document is not None

        # Act
        await repository.replace_chunks(
            document,
            [
                KnowledgeChunk(
                    enterprise_id="acme",
                    document_id=document_id,
                    chunk_index=0,
                    content="новый",
                )
            ],
        )
        await session.commit()
        chunks = await repository.list_chunks("acme", [document_id])

    # Assert
    assert [chunk.content for chunk in chunks] == ["новый"]


async def test_add_and_delete_document(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        document = KnowledgeDocument(
            enterprise_id="acme",
            title="Новый",
            source_filename="new.txt",
            source_path="external/new.txt",
            content_hash="hash-new",
        )

        # Act
        added = await repository.add_document(document)
        await session.commit()
        await repository.delete_document(added)
        await session.commit()

    # Assert
    assert added.id is not None
    async with session_factory() as session:
        assert await KnowledgeRepository(session).get_document("acme", added.id) is None


async def test_count_chunks(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    document_id = await add_document_with_chunks(session_factory, "acme", "Документ", ["a", "b"])

    # Act
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        count = await repository.count_chunks("acme", document_id)
        foreign_count = await repository.count_chunks("beta", document_id)

    # Assert
    assert count == 2
    assert foreign_count == 0


async def test_get_chunks_by_ids_returns_empty_for_no_ids(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    async with session_factory() as session:
        repository = KnowledgeRepository(session)

        # Act
        chunks = await repository.get_chunks_by_ids([])

    # Assert
    assert chunks == []


async def test_get_chunks_by_ids_returns_matching_chunks(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    # Arrange
    await add_document_with_chunks(session_factory, "acme", "Инструкция", ["первый", "второй"])
    async with session_factory() as session:
        repository = KnowledgeRepository(session)
        existing = (await repository.list_chunks("acme"))[0]

        # Act
        chunks = await repository.get_chunks_by_ids([existing.id, 999])

    # Assert
    assert [chunk.id for chunk in chunks] == [existing.id]
