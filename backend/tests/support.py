"""Shared test doubles and helpers for the layered test suites."""

from __future__ import annotations

import io
import json
import zipfile
from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.integrations.llm import LLMError, LLMNotConfiguredError, LLMTimeoutError
from app.knowledge.storage import KnowledgeStorage
from app.models.knowledge import KnowledgeChunk, KnowledgeDocument, KnowledgeDocumentStatus


class FakeLLM:
    """Deterministic LLM double that records prompts."""

    is_configured = True

    def __init__(self, answer: str = "Ответ на основе документов [1].") -> None:
        self.answer = answer
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return self.answer

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        self.calls.append((system_prompt, user_prompt))
        yield self.answer


class StreamingLLM:
    """LLM double that yields configured text deltas."""

    is_configured = True

    def __init__(self, deltas: list[str], error: Exception | None = None) -> None:
        self.deltas = deltas
        self.error = error
        self.calls: list[tuple[str, str]] = []

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise AssertionError("complete must not be called by the streaming path")

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        self.calls.append((system_prompt, user_prompt))
        if self.error is not None:
            raise self.error
        for delta in self.deltas:
            yield delta


class FailingLLM:
    """LLM double that fails if it is called unexpectedly."""

    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise AssertionError("LLM must not be called for an empty context")


class TimeoutLLM:
    """LLM double that always reports a timeout."""

    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMTimeoutError("timeout")


class UpstreamErrorLLM:
    """LLM double that reports a generic upstream failure."""

    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMError("upstream failed")


class NotConfiguredLLM:
    """LLM double that reports a missing configuration while completing."""

    is_configured = True

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise LLMNotConfiguredError("LLM is not configured")


class UnconfiguredLLM:
    """LLM double that advertises a missing configuration."""

    is_configured = False

    async def complete(self, system_prompt: str, user_prompt: str) -> str:
        raise AssertionError("an unconfigured LLM must not be called")

    async def stream(self, system_prompt: str, user_prompt: str) -> AsyncIterator[str]:
        raise AssertionError("an unconfigured LLM must not be called")
        yield ""  # pragma: no cover - makes this an async generator.


class FakeS3:
    """In-memory object storage double.

    Mimics the ``S3ObjectStorage`` API used by the services. ``error`` makes
    every write fail; ``get_errors`` makes downloads fail.
    """

    def __init__(
        self,
        error: Exception | None = None,
        delete_error: Exception | None = None,
    ) -> None:
        self.objects: dict[str, bytes] = {}
        self.content_types: dict[str, str] = {}
        self.error = error
        self.delete_error = delete_error
        self.deleted_prefixes: list[str] = []

    def put_object(self, key: str, body: bytes, content_type: str = "") -> None:
        if self.error is not None:
            raise self.error
        self.objects[key] = body
        self.content_types[key] = content_type

    def get_object(self, key: str) -> bytes:
        return self.objects[key]

    def delete_prefix(self, prefix: str) -> None:
        if self.delete_error is not None:
            raise self.delete_error
        if self.error is not None:
            raise self.error
        self.deleted_prefixes.append(prefix)
        for key in [key for key in self.objects if key.startswith(prefix)]:
            del self.objects[key]


class FakeMinerU:
    """MinerU double returning a pre-built result archive."""

    def __init__(self, archive: bytes | None = None, error: Exception | None = None) -> None:
        self.archive = archive
        self.error = error
        self.calls: list[tuple[str, bytes]] = []

    async def parse_document(self, filename: str, content: bytes) -> bytes:
        self.calls.append((filename, content))
        if self.error is not None:
            raise self.error
        assert self.archive is not None
        return self.archive


def build_chunk(
    chunk_id: int,
    document_id: int,
    content: str,
    chunk_index: int = 0,
    title: str = "Документ",
    page: int | None = 1,
    section: str | None = "Раздел",
    with_document: bool = True,
) -> KnowledgeChunk:
    """Build a detached chunk with an optional document relationship."""
    chunk = KnowledgeChunk(
        id=chunk_id,
        document_id=document_id,
        enterprise_id="acme",
        chunk_index=chunk_index,
        page=page,
        section=section,
        content=content,
    )
    if with_document:
        chunk.document = KnowledgeDocument(
            id=document_id,
            enterprise_id="acme",
            title=title,
            source_filename=f"{document_id}.txt",
            source_path=f"external/{document_id}.txt",
            content_hash=f"hash-{document_id}",
        )
    return chunk


def make_archive(blocks: list[dict[str, object]] | None = None) -> bytes:
    """Build a minimal MinerU ZIP archive with a structured content file."""
    payload = {
        "pages": [
            {
                "page_idx": 0,
                "blocks": blocks
                or [
                    {"type": "title", "content": "Монтаж оборудования"},
                    {
                        "type": "text",
                        "content": "Подключите датчик к разъёму и проверьте питание.",
                    },
                ],
            }
        ]
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("structured_content.json", json.dumps(payload, ensure_ascii=False))
        archive.writestr("markdown.md", "# Монтаж\n\nТекст")
    return buffer.getvalue()


async def add_document_with_chunks(
    session_factory: async_sessionmaker[AsyncSession],
    enterprise_id: str,
    title: str,
    contents: list[str],
    status: str = KnowledgeDocumentStatus.PROCESSED.value,
) -> int:
    """Insert one document with chunks and return its id."""
    async with session_factory() as session:
        document = KnowledgeDocument(
            enterprise_id=enterprise_id,
            title=title,
            source_filename=f"{title}.txt",
            source_path=f"external/{title}.txt",
            content_hash=f"hash-{enterprise_id}-{title}-{len(contents)}",
            status=status,
            chunk_count=len(contents),
        )
        session.add(document)
        await session.flush()
        for index, content in enumerate(contents):
            session.add(
                KnowledgeChunk(
                    document_id=document.id,
                    enterprise_id=enterprise_id,
                    chunk_index=index,
                    page=index + 1,
                    section="Раздел",
                    content=content,
                )
            )
        await session.commit()
        return document.id


async def create_source_document(
    session: AsyncSession,
    storage: KnowledgeStorage,
    filename: str = "manual.txt",
) -> KnowledgeDocument:
    """Persist a source file and register a matching uploaded document."""
    content = b"source document"
    source_path = storage.save_source("acme", filename, content)
    document = KnowledgeDocument(
        enterprise_id="acme",
        title=filename.rsplit(".", 1)[0],
        source_filename=filename,
        source_path=source_path,
        content_hash=f"hash-{filename}-{id(content)}",
        status=KnowledgeDocumentStatus.UPLOADED.value,
    )
    session.add(document)
    await session.commit()
    await session.refresh(document)
    return document
