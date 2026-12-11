"""Tests for extracting text blocks from MinerU output."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app.knowledge.parser import DocumentParseError, ParsedBlock, extract_blocks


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
