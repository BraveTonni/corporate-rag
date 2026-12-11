"""Extract readable text blocks from a MinerU output directory."""

# MinerU JSON is a dynamic external format; strict checks still apply to our types.
# pyright: reportUnknownArgumentType=false, reportUnknownMemberType=false, reportUnknownVariableType=false

from __future__ import annotations

import html
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

STRUCTURED_CONTENT_FILENAME = "structured_content.json"
MARKDOWN_FILENAME = "markdown.md"
MAX_SECTION_LENGTH = 500
TEXT_EXTENSIONS = frozenset({".md", ".txt", ".html", ".htm"})
"""Source extensions that can be indexed locally without MinerU."""

_HEADING_TYPES = frozenset({"title", "heading", "section_header", "doc_title"})
_SKIP_BLOCK_TYPES = frozenset(
    {
        "image",
        "chart",
        "seal",
        "header",
        "footer",
        "page_header",
        "page_footer",
        "page_number",
        "page_aside_text",
        "aside_text",
        "page_footnote",
    }
)
_TEXT_KEYS = (
    "text",
    "content",
    "table_body",
    "list_items",
    "code_body",
    "title_content",
    "paragraph_content",
    "caption",
)
_TEXT_CONTAINER_KEYS = frozenset(_TEXT_KEYS)
_STRUCTURAL_KEYS = frozenset(
    {
        "type",
        "sub_type",
        "bbox",
        "page_idx",
        "page_number",
        "page_no",
        "index",
        "angle",
        "score",
        "text_level",
        "level",
        "img_path",
        "image_path",
        "anchor",
        "format",
        "text_format",
        "content_tags",
        "block_tags",
        "metadata",
        "extensions",
        "pages",
        "blocks",
        "items",
        "schema",
        "schema_version",
        "producer",
        "file_suffix",
        "is_full_document",
    }
)
_HTML_BREAK = re.compile(r"</(?:tr|p|li|h[1-6]|div|table)>|<br\s*/?>", re.IGNORECASE)
_HTML_TAG = re.compile(r"<[^>]+>")
_MARKDOWN_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_MARKDOWN_IMAGE = re.compile(r"^!\[[^\]]*\]\([^)]*\)$")


@dataclass(frozen=True)
class ParsedBlock:
    """A unit of extracted document text with its source location."""

    text: str
    page: int | None = None
    section: str | None = None


class DocumentParseError(Exception):
    """Raised when MinerU output contains no usable text."""


def extract_blocks(processed_dir: Path) -> list[ParsedBlock]:
    """Return text blocks from ``processed_dir`` using the best available source.

    The order matches the knowledge base contract: ``structured_content.json``
    first, then ``*_content_list.json``, and plain Markdown only as a fallback.
    """
    root = Path(processed_dir)
    if not root.is_dir():
        raise DocumentParseError("MinerU output directory does not exist")

    for candidate in _find_named_files(root, [STRUCTURED_CONTENT_FILENAME]):
        payload = _load_json(candidate)
        if payload is None:
            continue
        blocks = _blocks_from_structured(payload)
        if blocks:
            return blocks

    content_list_candidates = _find_named_files(root, ["content_list.json"])
    content_list_candidates += [path for path in _find_glob_files(root, "*_content_list.json")]
    for candidate in _unique_paths(content_list_candidates):
        payload = _load_json(candidate)
        if not isinstance(payload, list):
            continue
        blocks = _blocks_from_content_list(payload)
        if blocks:
            return blocks

    markdown_candidates = _find_named_files(root, [MARKDOWN_FILENAME])
    markdown_candidates += _find_glob_files(root, "*.md")
    for candidate in _unique_paths(markdown_candidates):
        text = _read_text(candidate)
        if text is None:
            continue
        blocks = _blocks_from_markdown(text)
        if blocks:
            return blocks

    raise DocumentParseError("No readable text found in MinerU output")


def extract_text_blocks(filename: str, content: bytes) -> list[ParsedBlock]:
    """Extract blocks from a text source without calling MinerU.

    Markdown and plain text use the Markdown fallback parser; HTML is converted
    to plain text first. Raises :class:`DocumentParseError` when nothing usable
    is left.
    """
    suffix = Path(filename).suffix.lower()
    if suffix not in TEXT_EXTENSIONS:
        raise DocumentParseError("Source format requires MinerU")
    text = content.decode("utf-8", errors="replace")
    if suffix in {".html", ".htm"}:
        text = _html_to_text(text)
    blocks = _meaningful_blocks(_blocks_from_markdown(text))
    if not blocks:
        raise DocumentParseError("No readable text found in the uploaded document")
    return blocks


def _load_json(path: Path) -> Any:
    """Read a JSON file, logging and swallowing structural problems."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        logger.warning("Skipping unreadable MinerU JSON file: %s", path.name)
        return None


def _read_text(path: Path) -> str | None:
    """Read a Markdown file, logging and swallowing read errors."""
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        logger.warning("Skipping unreadable MinerU Markdown file: %s", path.name)
        return None


def _find_named_files(root: Path, names: list[str]) -> list[Path]:
    """Find files by exact name anywhere below root, shallow paths first."""
    found: list[Path] = []
    for name in names:
        found.extend(root.rglob(name))
    return _sorted_unique_files(root, found)


def _find_glob_files(root: Path, pattern: str) -> list[Path]:
    """Find files by glob below root, shallow paths first."""
    return _sorted_unique_files(root, list(root.rglob(pattern)))


def _sorted_unique_files(root: Path, paths: list[Path]) -> list[Path]:
    unique: dict[Path, Path] = {}
    resolved_root = root.resolve()
    for path in paths:
        try:
            resolved = path.resolve()
        except OSError:
            continue
        if not resolved.is_relative_to(resolved_root) or not resolved.is_file():
            continue
        unique[resolved] = path
    return sorted(
        unique.values(),
        key=lambda item: (len(item.relative_to(root).parts), item.as_posix()),
    )


def _unique_paths(paths: list[Path]) -> list[Path]:
    """Preserve order while dropping duplicate paths."""
    seen: set[Path] = set()
    result: list[Path] = []
    for path in paths:
        key = path.resolve()
        if key in seen:
            continue
        seen.add(key)
        result.append(path)
    return result


def _blocks_from_structured(payload: Any) -> list[ParsedBlock]:
    """Convert MinerU ``structured_content.json`` into text blocks."""
    pages = _structured_pages(payload)
    blocks: list[ParsedBlock] = []
    section: str | None = None
    for page_index, page in enumerate(pages):
        if not isinstance(page, dict):
            continue
        page_number = _page_number(page, page_index)
        raw_blocks = page.get("blocks")
        if raw_blocks is None:
            raw_blocks = page.get("items")
        if not isinstance(raw_blocks, list):
            continue
        section = _append_blocks(blocks, raw_blocks, page_number, section)
    return _meaningful_blocks(blocks)


def _structured_pages(payload: Any) -> list[Any]:
    """Return a list of page dictionaries from any supported payload shape."""
    if isinstance(payload, dict):
        pages = payload.get("pages")
        if isinstance(pages, list):
            return pages
        blocks = payload.get("blocks") or payload.get("items")
        if isinstance(blocks, list):
            return [payload]
        content_list = payload.get("content_list")
        if isinstance(content_list, list):
            return [{"blocks": content_list, "page_idx": 0}]
        return []
    if isinstance(payload, list):
        page_like = all(
            isinstance(item, dict) and ("blocks" in item or "items" in item) for item in payload
        )
        if page_like:
            return payload
        return [{"blocks": payload, "page_idx": 0}]
    return []


def _blocks_from_content_list(payload: list[Any]) -> list[ParsedBlock]:
    """Convert a flat MinerU content list into text blocks."""
    blocks: list[ParsedBlock] = []
    section: str | None = None
    if payload and all(isinstance(page, list) for page in payload):
        # ``*_content_list_v2.json`` is grouped by page.
        for page_index, page in enumerate(payload):
            section = _append_blocks(blocks, page, page_index + 1, section)
    else:
        section = _append_blocks(blocks, payload, None, section)
    return _meaningful_blocks(blocks)


def _append_blocks(
    result: list[ParsedBlock],
    raw_blocks: list[Any],
    default_page: int | None,
    section: str | None,
) -> str | None:
    """Append converted blocks and return the last seen section."""
    for raw in raw_blocks:
        if isinstance(raw, str):
            text = _normalize_text(raw)
            if text:
                result.append(ParsedBlock(text, default_page, section))
            continue
        if not isinstance(raw, dict):
            continue

        block_type = _block_type(raw)
        if block_type in _SKIP_BLOCK_TYPES:
            continue
        page = _block_page(raw, default_page)
        text = _block_text(raw, block_type)
        if not text:
            continue

        if _is_heading(raw, block_type):
            section = text[:MAX_SECTION_LENGTH]
        result.append(ParsedBlock(text, page, section))
    return section


def _block_type(block: dict[str, Any]) -> str:
    """Return a normalized block type."""
    value = block.get("type")
    return value.strip().lower() if isinstance(value, str) else ""


def _page_number(page: dict[str, Any], index: int) -> int | None:
    """Return a one-based page number for a structured page wrapper."""
    page_idx = page.get("page_idx")
    if isinstance(page_idx, int) and not isinstance(page_idx, bool):
        return page_idx + 1
    for key in ("page_number", "page_no", "page"):
        value = page.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return index + 1


def _block_page(block: dict[str, Any], default_page: int | None) -> int | None:
    """Return a one-based page number for one block, or the surrounding page."""
    page_idx = block.get("page_idx")
    if isinstance(page_idx, int) and not isinstance(page_idx, bool):
        return page_idx + 1
    for key in ("page_number", "page_no", "page"):
        value = block.get(key)
        if isinstance(value, int) and not isinstance(value, bool):
            return value
    return default_page


def _is_heading(block: dict[str, Any], block_type: str) -> bool:
    """Detect heading blocks from their type or heading level."""
    if block_type in _HEADING_TYPES:
        return True
    for key in ("text_level", "level"):
        level = block.get(key)
        if isinstance(level, int) and not isinstance(level, bool) and level >= 1:
            return True
    return False


def _block_text(block: dict[str, Any], block_type: str) -> str:
    """Extract normalized text from a single block."""
    parts: list[str] = []

    if block_type == "table":
        caption = _text_from_value(block.get("table_caption"))
        if caption:
            parts.append(caption)
        body = block.get("table_body")
        if body is None and "content" in block:
            body = block.get("content")
        rendered = _html_to_text(body) if isinstance(body, str) else _text_from_value(body)
        if rendered:
            parts.append(rendered)
        return _normalize_text("\n".join(parts))

    if isinstance(block.get("text"), str):
        parts.append(str(block["text"]))
    if "content" in block:
        parts.append(_text_from_value(block.get("content")))
    if "table_body" in block:
        parts.append(_html_to_text(block.get("table_body")))
    if "list_items" in block:
        parts.append(_text_from_value(block.get("list_items")))
    if "code_body" in block:
        parts.append(_text_from_value(block.get("code_body")))

    if not parts:
        parts.append(_text_from_value(block))
    return _normalize_text("\n".join(part for part in parts if part))


def _text_from_value(value: Any) -> str:
    """Recursively collect natural-language text from nested JSON values."""
    if isinstance(value, str):
        return _normalize_text(value)
    if isinstance(value, (bytes, bytearray)):
        return ""
    if isinstance(value, list):
        parts = (_text_from_value(item) for item in value)
        return _normalize_text("\n".join(part for part in parts if part))
    if isinstance(value, dict):
        preferred = [
            value[key]
            for key in _TEXT_KEYS
            if key in value and value[key] not in (None, "", [], {})
        ]
        if preferred:
            parts = (_text_from_value(item) for item in preferred)
            return _normalize_text("\n".join(part for part in parts if part))
        parts = (
            _text_from_value(item) for key, item in value.items() if key not in _STRUCTURAL_KEYS
        )
        return _normalize_text("\n".join(part for part in parts if part))
    return ""


def _html_to_text(value: Any) -> str:
    """Render a small HTML fragment (tables, captions) as plain text."""
    if not isinstance(value, str):
        return _text_from_value(value)
    with_breaks = _HTML_BREAK.sub("\n", value)
    without_tags = _HTML_TAG.sub(" ", with_breaks)
    return _normalize_text(html.unescape(without_tags))


def _normalize_text(value: str) -> str:
    """Collapse horizontal whitespace and blank lines but keep line structure."""
    text = str(value).replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in text.split("\n")]
    return "\n".join(line for line in lines if line).strip()


def _meaningful_blocks(blocks: list[ParsedBlock]) -> list[ParsedBlock]:
    """Drop blocks that contain no letters or digits."""
    return [block for block in blocks if _has_content(block.text)]


def _has_content(text: str) -> bool:
    """Return True when text has at least one alphanumeric character."""
    return any(char.isalnum() for char in text)


def _blocks_from_markdown(text: str) -> list[ParsedBlock]:
    """Convert Markdown (fallback format) into text blocks and sections."""
    blocks: list[ParsedBlock] = []
    section: str | None = None
    buffer: list[str] = []
    in_code_block = False

    def flush() -> None:
        nonlocal buffer
        content = _normalize_text("\n".join(buffer))
        buffer = []
        if content and _has_content(content):
            blocks.append(ParsedBlock(content, None, section))

    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            flush()
            in_code_block = not in_code_block
            continue
        if not in_code_block:
            heading = _MARKDOWN_HEADING.match(stripped)
            if heading:
                flush()
                title = _normalize_text(heading.group(2))
                if title and _has_content(title):
                    section = title[:MAX_SECTION_LENGTH]
                    blocks.append(ParsedBlock(title, None, section))
                continue
            if not stripped:
                flush()
                continue
            if _MARKDOWN_IMAGE.fullmatch(stripped):
                continue
        buffer.append(line)

    flush()
    return blocks
