"""Tests for the knowledge ingestion helpers: storage, parsing, chunking, MinerU."""

from __future__ import annotations

import io
import json
import stat
import zipfile
from pathlib import Path

import httpx
import pytest

from app.integrations.mineru import MinerUClient, MinerUError
from app.knowledge.chunking import TextChunk, chunk_blocks
from app.knowledge.parser import DocumentParseError, ParsedBlock, extract_blocks
from app.knowledge.storage import KnowledgeStorage, KnowledgeStorageError


def _zip_bytes(entries: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in entries.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def _zip_with_symlink(name: str, target: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo(name)
        info.create_system = 3
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, target)
    return buffer.getvalue()


def _storage(tmp_path: Path) -> KnowledgeStorage:
    storage = KnowledgeStorage(tmp_path / "knowledge")
    storage.ensure_layout()
    return storage


def test_save_source_sanitizes_name_and_stays_inside_external(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    relative = storage.save_source("enterprise-1", "../../My Report.PDF", b"%PDF-1.7 test")

    # Assert
    assert storage.external_dir.is_dir()
    assert storage.processed_dir.is_dir()
    assert relative.startswith("external/enterprise-1/")
    assert ".." not in relative
    assert relative.endswith(".pdf")

    saved = storage.resolve_external(relative)
    assert saved.is_file()
    assert saved.read_bytes() == b"%PDF-1.7 test"
    assert saved.is_relative_to(storage.external_dir.resolve())


def test_save_source_sanitizes_malicious_enterprise_and_filename(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    nested = storage.save_source("../../evil", "..\\..\\doc.txt", b"hello")

    # Assert
    assert ".." not in nested
    assert storage.resolve_external(nested).read_bytes() == b"hello"


@pytest.mark.parametrize(
    ("enterprise_id", "filename"),
    [
        ("enterprise-1", "malware.exe"),
        ("   ", "doc.txt"),
        ("enterprise-1", ""),
    ],
)
def test_save_source_rejects_unsupported_or_blank_input(
    tmp_path: Path, enterprise_id: str, filename: str
) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.save_source(enterprise_id, filename, b"x")

    # Assert
    # pytest.raises above is the check: an unsafe name/extension must be rejected.


@pytest.mark.parametrize("path_kind", ["relative", "absolute", "empty"])
def test_resolve_external_rejects_escapes(tmp_path: Path, path_kind: str) -> None:
    # Arrange
    storage = _storage(tmp_path)
    if path_kind == "relative":
        candidate = "../outside.txt"
    elif path_kind == "absolute":
        candidate = str((tmp_path / "outside.txt").resolve())
    else:
        candidate = ""

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.resolve_external(candidate)

    # Assert
    # pytest.raises above is the check: every escape attempt must be rejected.


def test_iter_source_files_lists_supported_documents(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.save_source("ent", "doc.txt", b"hello")
    (storage.external_dir / "notes.md").write_text("notes", encoding="utf-8")
    nested = storage.external_dir / "nested"
    nested.mkdir()
    (nested / "deep.txt").write_text("deep", encoding="utf-8")
    (storage.external_dir / "image.png").write_bytes(b"png")

    # Act
    files = list(storage.iter_source_files())

    # Assert
    names = {path.name for path in files}
    assert len(files) == 3
    assert {"notes.md", "deep.txt"} <= names
    assert any(name.endswith("_doc.txt") for name in names)
    assert "image.png" not in names
    assert all(path.is_relative_to(storage.external_dir.resolve()) for path in files)


def test_symlink_escape_is_ignored_and_rejected(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = storage.external_dir / "escape.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("symlinks are not supported on this platform")

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.resolve_external("escape.txt")

    # Assert
    assert "escape.txt" not in {path.name for path in storage.iter_source_files()}


def test_extract_zip_rejects_unsafe_members(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    unsafe_entries: list[dict[str, bytes]] = [
        {"../escape.txt": b"x"},
        {"/absolute.txt": b"x"},
        {"..\\escape.txt": b"x"},
        {"nested/../../escape.txt": b"x"},
    ]

    # Act
    for entries in unsafe_entries:
        with pytest.raises(KnowledgeStorageError):
            storage.extract_zip(1, _zip_bytes(entries))

    # Assert
    assert not storage.processed_dir_for(1).exists()
    assert not (tmp_path / "escape.txt").exists()


def test_extract_zip_rejects_symlink_member(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(2, _zip_with_symlink("link.txt", "/etc/passwd"))

    # Assert
    assert not storage.processed_dir_for(2).exists()


def test_extract_zip_writes_processed_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    archive = _zip_bytes(
        {
            "structured_content.json": b'{"pages": []}',
            "markdown.md": b"# Title",
            "images/page_0_image_0.png": b"\x89PNG",
        }
    )

    # Act
    target = storage.extract_zip(7, archive)

    # Assert
    assert target == storage.processed_dir_for(7) / "mineru"
    assert (target / "structured_content.json").read_bytes() == b'{"pages": []}'
    assert (target / "images" / "page_0_image_0.png").is_file()


def test_extract_zip_replaces_previous_processed_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    target = storage.extract_zip(7, _zip_bytes({"structured_content.json": b'{"pages": []}'}))

    # Act
    replaced = storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))

    # Assert
    assert replaced == target
    assert not (target / "structured_content.json").exists()
    assert (target / "markdown.md").read_bytes() == b"# New"


def test_delete_processed_removes_layout(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))

    # Act
    storage.delete_processed(7)

    # Assert
    assert not storage.processed_dir_for(7).exists()


def test_delete_processed_is_idempotent(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    storage.extract_zip(7, _zip_bytes({"markdown.md": b"# New"}))
    storage.delete_processed(7)

    # Act
    storage.delete_processed(7)

    # Assert
    # Deleting an already absent layout must not raise.


def test_extract_zip_enforces_uncompressed_limit(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)
    big_archive = _zip_bytes({"large.bin": b"x" * 4096})

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(8, big_archive, max_uncompressed_bytes=100)

    # Assert
    assert not storage.processed_dir_for(8).exists()


def test_extract_zip_rejects_invalid_archive(tmp_path: Path) -> None:
    # Arrange
    storage = _storage(tmp_path)

    # Act
    with pytest.raises(KnowledgeStorageError):
        storage.extract_zip(9, b"definitely not a zip archive")

    # Assert
    assert not storage.processed_dir_for(9).exists()


def test_extract_blocks_from_structured_content(tmp_path: Path) -> None:
    # Arrange
    processed = tmp_path / "mineru"
    processed.mkdir()
    payload = {
        "pages": [
            {
                "page_idx": 0,
                "blocks": [
                    {"type": "title", "content": "1 Introduction"},
                    {
                        "type": "text",
                        "content": [
                            {"type": "text", "content": "First paragraph."},
                            {"type": "text", "content": "Continued."},
                        ],
                    },
                    {"type": "header", "content": "Running header"},
                    {"type": "page_number", "content": "12"},
                    {"type": "image", "content": "images/page_0_image_0.png"},
                    {
                        "type": "table",
                        "content": [
                            {"type": "text", "content": "Cell A"},
                            {"type": "text", "content": "Cell B"},
                        ],
                    },
                ],
            },
            {"page_idx": 1, "blocks": [{"type": "text", "content": "Second page."}]},
        ]
    }
    (processed / "structured_content.json").write_text(json.dumps(payload), encoding="utf-8")

    # Act
    blocks = extract_blocks(processed)

    # Assert
    texts = [block.text for block in blocks]
    assert blocks[0] == ParsedBlock("1 Introduction", 1, "1 Introduction")
    assert "Running header" not in texts
    assert "12" not in texts
    assert "images/page_0_image_0.png" not in texts

    body = next(block for block in blocks if "First paragraph." in block.text)
    assert body.page == 1
    assert body.section == "1 Introduction"
    assert any("Cell A" in text for text in texts)

    second = next(block for block in blocks if block.text == "Second page.")
    assert second.page == 2
    assert second.section == "1 Introduction"


def test_extract_blocks_prefers_content_list_over_markdown(tmp_path: Path) -> None:
    # Arrange
    processed = tmp_path / "mineru"
    processed.mkdir()
    payload = [
        {"type": "text", "text": "Heading", "text_level": 1, "page_idx": 0},
        {"type": "text", "text": "Body text.", "page_idx": 0},
        {"type": "page_number", "text": "7", "page_idx": 0},
        {
            "type": "table",
            "table_caption": ["Table 1"],
            "table_body": "<table><tr><td>Cell value</td></tr></table>",
            "page_idx": 2,
        },
        {"type": "equation", "text": "x = y", "page_idx": 2},
    ]
    (processed / "doc_content_list.json").write_text(json.dumps(payload), encoding="utf-8")
    (processed / "markdown.md").write_text(
        "# Ignored markdown\n\nShould not win.", encoding="utf-8"
    )

    # Act
    blocks = extract_blocks(processed)

    # Assert
    texts = [block.text for block in blocks]
    assert "Ignored markdown" not in texts
    assert blocks[0] == ParsedBlock("Heading", 1, "Heading")

    body = next(block for block in blocks if block.text == "Body text.")
    assert body.page == 1
    assert body.section == "Heading"

    table = next(block for block in blocks if "Cell value" in block.text)
    assert table.page == 3
    assert "Table 1" in table.text

    equation = next(block for block in blocks if block.text == "x = y")
    assert equation.page == 3
    assert equation.section == "Heading"


def test_extract_markdown_fallback_builds_sections(tmp_path: Path) -> None:
    # Arrange
    processed = tmp_path / "markdown"
    processed.mkdir()
    (processed / "markdown.md").write_text(
        "# Overview\n\nFirst paragraph.\n\n## Details\n\nSecond paragraph."
        "\n\n![image](images/a.png)\n",
        encoding="utf-8",
    )

    # Act
    blocks = extract_blocks(processed)

    # Assert
    assert blocks[0] == ParsedBlock("Overview", None, "Overview")
    assert next(block for block in blocks if block.text == "First paragraph.").section == "Overview"
    assert next(block for block in blocks if block.text == "Second paragraph.").section == "Details"
    assert all(block.page is None for block in blocks)


def test_extract_blocks_raises_for_empty_markdown(tmp_path: Path) -> None:
    # Arrange
    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / "markdown.md").write_text("   \n\n", encoding="utf-8")

    # Act
    with pytest.raises(DocumentParseError):
        extract_blocks(empty)

    # Assert
    # pytest.raises above is the check: empty content must not parse.


def test_extract_blocks_raises_for_missing_directory(tmp_path: Path) -> None:
    # Arrange
    missing = tmp_path / "missing"

    # Act
    with pytest.raises(DocumentParseError):
        extract_blocks(missing)

    # Assert
    # pytest.raises above is the check: a missing document must not parse.


def test_chunk_blocks_preserves_words_page_and_section() -> None:
    # Arrange
    words = " ".join(f"token{index}" for index in range(200))
    blocks = [
        ParsedBlock("Introduction", 2, "Introduction"),
        ParsedBlock(words, 2, "Introduction"),
        ParsedBlock("Appendix text.", 3, "Appendix"),
    ]

    # Act
    chunks = chunk_blocks(blocks, max_chars=150, overlap=40)

    # Assert
    assert len(chunks) >= 2
    assert all(chunk.content and chunk.content == chunk.content.strip() for chunk in chunks)
    assert all(len(chunk.content) <= 150 for chunk in chunks)

    intro_chunks = [chunk for chunk in chunks if chunk.page == 2]
    assert len(intro_chunks) > 1
    allowed = set(words.split()) | {"Introduction"}
    for chunk in intro_chunks:
        assert chunk.section == "Introduction"
        assert set(chunk.content.split()) <= allowed

    assert [chunk for chunk in chunks if chunk.page == 3] == [
        TextChunk("Appendix text.", 3, "Appendix")
    ]
    assert intro_chunks[0].content.split()[-1] in intro_chunks[1].content.split()


def test_chunk_blocks_returns_empty_for_blank_blocks() -> None:
    # Arrange
    empty_blocks: list[ParsedBlock] = []
    blank_blocks = [ParsedBlock("   "), ParsedBlock("\n\n")]

    # Act
    results = [chunk_blocks(empty_blocks), chunk_blocks(blank_blocks)]

    # Assert
    assert results[0] == []
    assert results[1] == []


def test_chunk_blocks_keeps_short_block_intact() -> None:
    # Arrange
    blocks = [ParsedBlock("Short text.", 5, "Section")]

    # Act
    chunks = chunk_blocks(blocks)

    # Assert
    assert chunks == [TextChunk("Short text.", 5, "Section")]


def test_chunk_blocks_without_overlap_preserves_all_words() -> None:
    # Arrange
    words = "one two three four five six seven eight nine ten".split()
    blocks = [ParsedBlock(" ".join(words))]

    # Act
    chunks = chunk_blocks(blocks, max_chars=12, overlap=0)

    # Assert
    assert len(chunks) > 1
    assert " ".join(chunk.content for chunk in chunks).split() == words


def test_chunk_blocks_does_not_split_long_word() -> None:
    # Arrange
    long_word = "x" * 50
    blocks = [ParsedBlock(long_word)]

    # Act
    chunks = chunk_blocks(blocks, max_chars=10, overlap=2)

    # Assert
    assert chunks == [TextChunk(long_word, None, None)]


@pytest.mark.parametrize(
    ("max_chars", "overlap"),
    [
        (10, 10),
        (0, 0),
    ],
)
def test_chunk_blocks_rejects_invalid_configuration(max_chars: int, overlap: int) -> None:
    # Arrange
    blocks = [ParsedBlock("text")]

    # Act
    with pytest.raises(ValueError):
        chunk_blocks(blocks, max_chars=max_chars, overlap=overlap)

    # Assert
    # pytest.raises above is the check: invalid chunking parameters must be rejected.


async def test_mineru_successful_task_flow() -> None:
    # Arrange
    result_archive = _zip_bytes(
        {"markdown.md": b"# Parsed", "structured_content.json": b'{"pages": []}'}
    )
    requests: list[httpx.Request] = []
    polls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal polls
        requests.append(request)
        if request.method == "POST" and request.url.path == "/v1/tasks":
            body = json.loads(request.content)
            assert body["output_formats"] == ["default"]
            assert body["tier"] == "standard"
            assert body["files"] == [{"file_name": "report.pdf", "bytes": 3}]
            return httpx.Response(
                202,
                json={
                    "task_id": "job-1",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-1",
                            "file_name": "report.pdf",
                            "status": "waiting-file",
                            "upload": {
                                "url": "https://storage.test/upload?token=abc",
                                "headers": {"X-Signed": "yes"},
                                "expires_at": 1800003600,
                            },
                        }
                    ],
                },
            )
        if request.method == "PUT" and request.url.host == "storage.test":
            assert request.headers.get("X-Signed") == "yes"
            assert "Authorization" not in request.headers
            assert request.content == b"abc"
            return httpx.Response(200, json={"status": "ok"})
        if request.method == "GET" and request.url.path == "/v1/tasks/job-1":
            polls += 1
            if polls == 1:
                return httpx.Response(
                    200,
                    json={
                        "task_id": "job-1",
                        "status": "running",
                        "files": [{"file_id": "file-1", "status": "running"}],
                    },
                )
            return httpx.Response(
                200,
                json={
                    "task_id": "job-1",
                    "status": "completed",
                    "files": [
                        {
                            "file_id": "file-1",
                            "status": "completed",
                            "result_url": "http://mineru.test/v1/files/file-1/content",
                        }
                    ],
                },
            )
        if request.method == "GET" and request.url.path == "/v1/files/file-1/content":
            assert request.headers["Authorization"] == "Bearer secret"
            return httpx.Response(200, content=result_archive)
        raise AssertionError(f"unexpected request: {request.method} {request.url}")

    client = MinerUClient(
        "http://mineru.test",
        api_key="secret",
        timeout=5.0,
        poll_interval=0.01,
        tier="standard",
        transport=httpx.MockTransport(handler),
    )

    # Act
    archive = await client.parse_document("docs/report.pdf", b"abc")

    # Assert
    assert archive == result_archive
    assert requests[0].headers["Authorization"] == "Bearer secret"


async def test_mineru_failed_task_message_is_safe() -> None:
    # Arrange
    failed_task = {
        "task_id": "job-2",
        "status": "failed",
        "error": {"code": "parse_error", "message": "secret body /internal/path?token=abc"},
        "files": [
            {
                "file_id": "file-2",
                "status": "failed",
                "error": {"code": "parse_error", "message": "secret body"},
            }
        ],
    }

    def failed_task_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-2",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-2",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-2", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        return httpx.Response(200, json=failed_task)

    client = MinerUClient(
        "http://mineru.test",
        api_key="super-secret",
        timeout=5.0,
        poll_interval=0.01,
        transport=httpx.MockTransport(failed_task_handler),
    )

    # Act
    with pytest.raises(MinerUError) as error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    message = str(error.value)
    assert "super-secret" not in message
    assert "token=abc" not in message
    assert "secret body" not in message


async def test_mineru_server_error_raises_safe_error() -> None:
    # Arrange
    def server_error_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, json={"error": {"message": "internal failure"}})

    client = MinerUClient("http://mineru.test", transport=httpx.MockTransport(server_error_handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    # pytest.raises above is the check: a 5xx response must become MinerUError.


async def test_mineru_network_error_does_not_leak_url() -> None:
    # Arrange
    def connection_error_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectTimeout("timed out for http://mineru.test?api_key=leaked")

    client = MinerUClient(
        "http://mineru.test", transport=httpx.MockTransport(connection_error_handler)
    )

    # Act
    with pytest.raises(MinerUError) as network_error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    assert "api_key=leaked" not in str(network_error.value)


async def test_mineru_invalid_archive_raises_safe_error() -> None:
    # Arrange
    def bad_archive_handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-3",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-3",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-3", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        if request.url.path == "/v1/tasks/job-3":
            return httpx.Response(
                200,
                json={
                    "task_id": "job-3",
                    "status": "completed",
                    "files": [
                        {
                            "file_id": "file-3",
                            "status": "completed",
                            "result_url": "http://mineru.test/v1/files/file-3/content",
                        }
                    ],
                },
            )
        return httpx.Response(200, content=b"this is not a zip archive")

    client = MinerUClient("http://mineru.test", transport=httpx.MockTransport(bad_archive_handler))

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    # pytest.raises above is the check: a non-zip result must become MinerUError.


async def test_mineru_rejects_empty_file_without_network() -> None:
    # Arrange
    client = MinerUClient("http://mineru.test")

    # Act
    with pytest.raises(MinerUError):
        await client.parse_document("doc.pdf", b"")

    # Assert
    # pytest.raises above is the check: empty input must be rejected.


async def test_mineru_polling_timeout() -> None:
    # Arrange
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(
                202,
                json={
                    "task_id": "job-4",
                    "status": "waiting-file",
                    "files": [
                        {
                            "file_id": "file-4",
                            "status": "waiting-file",
                            "upload": {"url": "http://mineru.test/upload/file-4", "headers": {}},
                        }
                    ],
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={})
        return httpx.Response(
            200,
            json={
                "task_id": "job-4",
                "status": "running",
                "files": [{"file_id": "file-4", "status": "running"}],
            },
        )

    client = MinerUClient(
        "http://mineru.test",
        timeout=0.15,
        poll_interval=0.01,
        transport=httpx.MockTransport(handler),
    )

    # Act
    with pytest.raises(MinerUError) as error:
        await client.parse_document("doc.pdf", b"abc")

    # Assert
    assert "timed out" in str(error.value).lower()
