"""Edge-case tests for the MinerU output parser."""

import json
from pathlib import Path

import pytest

from app.knowledge.parser import (
    DocumentParseError,
    ParsedBlock,
    _text_from_value,
    extract_blocks,
    extract_text_blocks,
)


def _processed(tmp_path: Path, name: str = "mineru") -> Path:
    directory = tmp_path / name
    directory.mkdir()
    return directory


def _write_json(directory: Path, filename: str, payload: object) -> None:
    (directory / filename).write_text(json.dumps(payload), encoding="utf-8")


def test_unreadable_structured_json_falls_back_to_content_list(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "structured_content.json").mkdir()
    _write_json(
        directory,
        "doc_content_list.json",
        [{"type": "text", "text": "Fallback content", "page_idx": 0}],
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Fallback content"]


def test_non_list_content_list_is_skipped(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(directory, "content_list.json", {"blocks": []})
    (directory / "markdown.md").write_text("# Fallback\n\nText body.", encoding="utf-8")

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0] == ParsedBlock("Fallback", None, "Fallback")


def test_unreadable_markdown_raises_parse_error(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "markdown.md").mkdir()

    # Act
    with pytest.raises(DocumentParseError):
        extract_blocks(directory)

    # Assert
    # A directory named like the fallback file must be skipped, not crash.


def test_structured_payload_with_root_blocks(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        {"blocks": [{"type": "text", "text": "Root block"}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Root block"]
    assert blocks[0].page == 1


def test_structured_payload_with_content_list_key(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        {"content_list": [{"type": "text", "text": "Nested list"}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Nested list"]
    assert blocks[0].page == 1


def test_structured_payload_with_page_list(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        [{"blocks": [{"type": "text", "text": "Page block"}]}],
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Page block"]


def test_structured_payload_with_flat_block_list(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        [None, {"type": "text", "text": "Flat block"}],
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Flat block"]


def test_structured_pages_support_items_and_skip_invalid_pages(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        {
            "pages": [
                "not a page",
                {"blocks": "not a list"},
                {"items": [{"type": "text", "text": "From items"}]},
            ]
        },
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["From items"]


def test_structured_blocks_accept_strings_and_skip_invalid_entries(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        {
            "pages": [
                {
                    "page_idx": 0,
                    "blocks": [
                        "plain line",
                        42,
                        {"type": "text"},
                        {"type": "text", "text": "Real block"},
                    ],
                }
            ]
        },
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["plain line", "Real block"]


@pytest.mark.parametrize(
    ("page", "expected_page"),
    [
        ({"page_number": 5}, 5),
        ({"page_no": 7}, 7),
        ({"page": 9}, 9),
        ({"page_idx": 2}, 3),
        ({}, 1),
    ],
)
def test_structured_page_numbers_are_resolved(
    tmp_path: Path,
    page: dict[str, int],
    expected_page: int,
) -> None:
    # Arrange
    directory = _processed(tmp_path)
    payload = {
        "pages": [
            {
                **page,
                "blocks": [{"type": "text", "text": "Page text"}],
            }
        ]
    }
    _write_json(directory, "structured_content.json", payload)

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0].page == expected_page


@pytest.mark.parametrize(
    ("block", "expected_page"),
    [
        ({"type": "text", "text": "A", "page_idx": 1}, 2),
        ({"type": "text", "text": "A", "page_number": 2}, 2),
        ({"type": "text", "text": "A", "page_no": 3}, 3),
        ({"type": "text", "text": "A", "page": 4}, 4),
    ],
)
def test_block_page_numbers_are_resolved(
    tmp_path: Path,
    block: dict[str, object],
    expected_page: int,
) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "structured_content.json",
        {"pages": [{"page_idx": 0, "blocks": [block]}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0].page == expected_page


def test_block_text_collects_all_supported_fields(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    block = {
        "type": "text",
        "text": "Main text",
        "content": "Content",
        "table_body": "<p>Body</p>",
        "list_items": ["one", "two"],
        "code_body": "print(1)",
    }
    _write_json(
        directory,
        "structured_content.json",
        {"pages": [{"blocks": [block]}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    text = blocks[0].text
    assert "Main text" in text
    assert "Content" in text
    assert "Body" in text
    assert "one" in text
    assert "print(1)" in text


def test_table_block_uses_content_when_body_is_missing(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    block = {
        "type": "table",
        "table_caption": ["Таблица 1"],
        "content": [{"text": "Cell inside content"}],
    }
    _write_json(
        directory,
        "structured_content.json",
        {"pages": [{"blocks": [block]}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert "Таблица 1" in blocks[0].text
    assert "Cell inside content" in blocks[0].text


def test_block_text_handles_bytes_and_nested_structures(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    blocks_payload = [
        {"type": "text", "content": {"nested": {"text": "Deep value"}}},
    ]
    _write_json(
        directory,
        "structured_content.json",
        {"pages": [{"blocks": blocks_payload}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [block.text for block in blocks] == ["Deep value"]
    assert _text_from_value(b"raw bytes") == ""


def test_html_to_text_accepts_non_string_values(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    block = {"type": "text", "text": "Title", "table_body": [{"content": "Nested cell"}]}
    _write_json(
        directory,
        "structured_content.json",
        {"pages": [{"blocks": [block]}]},
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert "Nested cell" in blocks[0].text


def test_content_list_grouped_by_page(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(
        directory,
        "doc_content_list.json",
        [
            [{"type": "text", "text": "Page one"}],
            [{"type": "text", "text": "Page two"}],
        ],
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert [(block.text, block.page) for block in blocks] == [
        ("Page one", 1),
        ("Page two", 2),
    ]


def test_markdown_code_fences_and_empty_headings(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "markdown.md").write_text(
        "# Заголовок\n\n```\n# not a heading\n```\n\n## !!!\n\nFinal paragraph.",
        encoding="utf-8",
    )

    # Act
    blocks = extract_blocks(directory)

    # Assert
    texts = [block.text for block in blocks]
    assert "Заголовок" in texts
    assert "Final paragraph." in texts
    assert any("# not a heading" in text for text in texts)
    assert "!!!" not in texts


def test_unresolvable_paths_are_ignored(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "bad.md").write_text("# Bad", encoding="utf-8")
    (directory / "good.md").write_text("# Good\n\nBody.", encoding="utf-8")
    original_resolve = Path.resolve

    def flaky_resolve(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "bad.md":
            raise OSError("cannot resolve")
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", flaky_resolve)

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert "Bad" not in [block.text for block in blocks]
    assert blocks[0] == ParsedBlock("Good", None, "Good")


def test_paths_resolving_outside_root_are_ignored(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "escape.md").write_text("# Escape\n\nSecret.", encoding="utf-8")
    (directory / "inside.md").write_text("# Inside\n\nBody.", encoding="utf-8")
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside", encoding="utf-8")
    original_resolve = Path.resolve

    def resolving_outside(self: Path, *args: object, **kwargs: object) -> Path:
        if self.name == "escape.md":
            return outside
        return original_resolve(self)

    monkeypatch.setattr(Path, "resolve", resolving_outside)

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert "Escape" not in [block.text for block in blocks]
    assert blocks[0] == ParsedBlock("Inside", None, "Inside")


def test_empty_structured_payload_falls_back_to_markdown(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(directory, "structured_content.json", {})
    (directory / "markdown.md").write_text("# Markdown\n\nFallback body.", encoding="utf-8")

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0] == ParsedBlock("Markdown", None, "Markdown")


def test_corrupt_structured_json_falls_back_to_markdown(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "structured_content.json").write_text("not json at all", encoding="utf-8")
    (directory / "markdown.md").write_text("# Fallback\n\nBody.", encoding="utf-8")

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0] == ParsedBlock("Fallback", None, "Fallback")


def test_scalar_structured_payload_is_ignored(tmp_path: Path) -> None:
    # Arrange
    directory = _processed(tmp_path)
    _write_json(directory, "structured_content.json", 42)
    (directory / "markdown.md").write_text("# Only markdown", encoding="utf-8")

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0] == ParsedBlock("Only markdown", None, "Only markdown")


def test_unreadable_markdown_file_is_skipped(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Arrange
    directory = _processed(tmp_path)
    (directory / "broken.md").write_text("# Broken", encoding="utf-8")
    (directory / "good.md").write_text("# Good\n\nBody.", encoding="utf-8")
    origin_read_text = Path.read_text

    def flaky_read_text(self: Path, *args: object, **kwargs: object) -> str:
        if self.name == "broken.md":
            raise OSError("cannot read")
        return origin_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", flaky_read_text)

    # Act
    blocks = extract_blocks(directory)

    # Assert
    assert blocks[0] == ParsedBlock("Good", None, "Good")


def test_extract_text_blocks_reads_markdown_locally() -> None:
    # Arrange
    content = "# Монтаж\n\nДатчик крепится к раме.".encode()

    # Act
    blocks = extract_text_blocks("notes.md", content)

    # Assert
    assert [block.text for block in blocks] == ["Монтаж", "Датчик крепится к раме."]


def test_extract_text_blocks_converts_html() -> None:
    # Arrange
    content = "<html><body><p>Монтаж датчика</p><p>Проверка питания</p></body></html>".encode()

    # Act
    blocks = extract_text_blocks("manual.html", content)

    # Assert
    assert "Монтаж датчика" in " ".join(block.text for block in blocks)


def test_extract_text_blocks_rejects_binary_format() -> None:
    # Arrange
    content = b"%PDF-1.7"

    # Act
    with pytest.raises(DocumentParseError, match="requires MinerU"):
        extract_text_blocks("scan.pdf", content)

    # Assert
    # Binary documents must go through MinerU instead of local parsing.


def test_extract_text_blocks_rejects_empty_text() -> None:
    # Arrange
    content = b"   \n\n  "

    # Act
    with pytest.raises(DocumentParseError, match="No readable text"):
        extract_text_blocks("empty.txt", content)

    # Assert
    # A whitespace-only upload must not create an empty document.
