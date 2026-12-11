"""Split parsed document blocks into overlapping text chunks."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from app.knowledge.parser import ParsedBlock

_WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class TextChunk:
    """A searchable text fragment with its source location."""

    content: str
    page: int | None
    section: str | None


def chunk_blocks(
    blocks: Sequence[ParsedBlock],
    max_chars: int = 1200,
    overlap: int = 200,
) -> list[TextChunk]:
    """Group adjacent blocks into chunks of at most ``max_chars`` characters.

    Words are never split, ``page`` and ``section`` are inherited from the
    contributing blocks, and overlap characters are repeated between chunks.
    """
    if max_chars <= 0:
        raise ValueError("max_chars must be positive")
    if overlap < 0:
        raise ValueError("overlap must not be negative")
    if overlap >= max_chars:
        raise ValueError("overlap must be smaller than max_chars")

    groups: list[tuple[int | None, str | None, list[str]]] = []
    for block in blocks:
        text = block.text.strip()
        if not text:
            continue
        if groups and groups[-1][0] == block.page and groups[-1][1] == block.section:
            groups[-1][2].append(text)
        else:
            groups.append((block.page, block.section, [text]))

    chunks: list[TextChunk] = []
    for page, section, texts in groups:
        combined = "\n".join(texts)
        for piece in _split_text(combined, max_chars, overlap):
            chunks.append(TextChunk(piece, page, section))
    return chunks


def _split_text(text: str, max_chars: int, overlap: int) -> list[str]:
    """Split text into word-aligned windows with a character overlap."""
    words = [(match.start(), match.end()) for match in _WORD.finditer(text)]
    if not words:  # pragma: no cover - callers drop blank blocks before splitting.
        return []

    pieces: list[str] = []
    total = len(words)
    index = 0
    while index < total:
        end = index
        length = 0
        while end < total:
            word_length = words[end][1] - words[end][0]
            candidate = word_length if end == index else length + 1 + word_length
            if end > index and candidate > max_chars:
                break
            length = candidate
            end += 1
            if length >= max_chars:
                break

        if end == index:  # pragma: no cover - unreachable: the inner loop always advances.
            # A single word longer than max_chars: keep it whole rather than split.
            end = index + 1
            length = words[index][1] - words[index][0]

        piece = text[words[index][0] : words[end - 1][1]].strip()
        if piece:
            pieces.append(piece)
        if end >= total:
            break

        next_index = end
        if overlap > 0:
            candidate = end
            overlap_length = 0
            while candidate > index:
                candidate -= 1
                word_length = words[candidate][1] - words[candidate][0]
                grown = word_length if candidate == end - 1 else overlap_length + 1 + word_length
                if grown > overlap:
                    candidate += 1
                    break
                overlap_length = grown
            if candidate <= index:
                candidate = end
            next_index = max(candidate, index + 1)
        index = next_index

    return pieces
