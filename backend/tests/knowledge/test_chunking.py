"""Tests for grouping parsed blocks into overlapping chunks."""

from __future__ import annotations

import pytest

from app.knowledge.chunking import TextChunk, chunk_blocks
from app.knowledge.parser import ParsedBlock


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


def test_chunk_blocks_rejects_negative_overlap() -> None:
    # Arrange
    blocks = [ParsedBlock("some text")]

    # Act
    with pytest.raises(ValueError, match="overlap"):
        chunk_blocks(blocks, max_chars=100, overlap=-1)

    # Assert
    # A negative overlap must be rejected instead of producing duplicated text.


def test_chunk_blocks_resets_overlap_when_it_covers_whole_piece() -> None:
    # Arrange
    words = " ".join(list("abcdefghij") * 2)
    blocks = [ParsedBlock(words)]

    # Act
    chunks = chunk_blocks(blocks, max_chars=10, overlap=9)

    # Assert
    assert len(chunks) == 4
    assert all(len(chunk.content) <= 10 for chunk in chunks)
    assert " ".join(chunk.content for chunk in chunks).split() == words.split()
