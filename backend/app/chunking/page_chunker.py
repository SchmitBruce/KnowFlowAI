"""Page aware chunking.

A chunk never crosses a page boundary: a citation that says "page 3" must not
contain text from page 4. The baseline chunked the concatenated document and
then guessed the page from a 50 character snippet, which produced wrong page
numbers whenever two short pages merged into one chunk (ARCHITECTURE 2.5).
Page scoped chunking follows the pdf-chat-main reference template, see
DEVELOPMENT_PLAN 1.3.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from app.parsers.base import PageText

# Latin sentences end with punctuation *and* a space; CJK sentences end with a
# full-width mark and no space at all. Splitting only on the Latin form left
# Chinese and Japanese pages as one unbounded run of text.
SENTENCE_BOUNDARY = re.compile(r"(?<=[.!?])\s+|(?<=[。！？；])")


@dataclass(frozen=True)
class Chunk:
    """One embeddable unit of text plus where it came from."""

    text: str
    page_number: int | None
    chunk_index: int


def split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split one page at paragraph, then sentence, then character boundaries.

    Every returned chunk is at most ``chunk_size`` characters. The boundary
    passes cannot promise that on their own: one "sentence" longer than the
    limit (a table dump, a wall of CJK text without full-width stops) survives
    them whole, so oversized pieces are windowed afterwards.
    """
    return [
        window
        for chunk in _split_on_boundaries(text, chunk_size, chunk_overlap)
        for window in _window(chunk, chunk_size, chunk_overlap)
    ]


def _window(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Cut one piece into overlapping windows of at most ``chunk_size``."""
    if len(text) <= chunk_size:
        return [text]

    step = max(1, chunk_size - chunk_overlap)
    windows = [text[start : start + chunk_size] for start in range(0, len(text), step)]
    return [window for window in windows if window.strip()]


def _split_on_boundaries(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split at the largest boundary that fits; may still exceed ``chunk_size``."""
    if len(text) <= chunk_size:
        return [text]

    parts = text.split("\n\n")
    chunks: list[str] = []
    current_chunk = ""

    for part in parts:
        if len(current_chunk) + len(part) + 2 > chunk_size:
            if current_chunk:
                chunks.append(current_chunk)
                overlap_text = (
                    current_chunk[-chunk_overlap:]
                    if chunk_overlap < len(current_chunk)
                    else current_chunk
                )
                current_chunk = overlap_text + "\n\n" + part
            else:
                current_chunk = part
        elif current_chunk:
            current_chunk += "\n\n" + part
        else:
            current_chunk = part

        if len(current_chunk) > chunk_size:
            sentences = SENTENCE_BOUNDARY.split(current_chunk)
            temp_chunk = ""
            for sentence in sentences:
                if len(temp_chunk) + len(sentence) > chunk_size:
                    if temp_chunk:
                        chunks.append(temp_chunk)
                        temp_chunk = sentence
                    else:
                        chunks.append(sentence[:chunk_size])
                        temp_chunk = sentence[chunk_size:]
                else:
                    temp_chunk += " " + sentence
            current_chunk = temp_chunk.strip()

    if current_chunk:
        chunks.append(current_chunk)
    return chunks


def chunk_pages(
    pages: Iterable[PageText],
    chunk_size: int,
    chunk_overlap: int,
) -> list[Chunk]:
    """Chunk every page separately, numbering chunks across the document."""
    chunks: list[Chunk] = []
    for page in pages:
        if not page.text or not page.text.strip():
            continue

        for text in split_text(page.text, chunk_size, chunk_overlap):
            if not text.strip():
                continue
            chunks.append(
                Chunk(
                    text=text,
                    page_number=page.page_number,
                    chunk_index=len(chunks),
                )
            )
    return chunks
