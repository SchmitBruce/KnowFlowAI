"""DOCX parsing with python-docx.

Word stores no physical pagination, but a DOCX exported from a PDF (or written
with explicit page breaks) does carry them: ``w:br w:type="page"``,
``w:lastRenderedPageBreak`` and section breaks. Those markers are treated as
logical page boundaries. A document with no marker at all stays one page whose
page number is unknown, because Word reflows it on open and a fabricated page
number would make every citation point at the wrong address.

Text is read from the XML body in document order rather than from
``document.paragraphs``. The old walk only saw top-level paragraphs, so every
table cell, text box and content control after the first page was silently
dropped (KF-009).
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from app.parsers.base import (
    NO_TEXT_MESSAGE,
    CorruptDocumentError,
    EmptyDocumentError,
    PageText,
    ParsedDocument,
)

logger = logging.getLogger(__name__)

WORD_NAMESPACE = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
MARKUP_COMPATIBILITY_NAMESPACE = (
    "http://schemas.openxmlformats.org/markup-compatibility/2006"
)


def _w(tag: str) -> str:
    return f"{{{WORD_NAMESPACE}}}{tag}"


W_PARAGRAPH = _w("p")
W_TABLE = _w("tbl")
W_ROW = _w("tr")
W_CELL = _w("tc")
W_TEXT = _w("t")
W_BREAK = _w("br")
W_TAB = _w("tab")
W_LAST_RENDERED_BREAK = _w("lastRenderedPageBreak")
W_DELETED = _w("del")
W_MOVED_FROM = _w("moveFrom")
MC_FALLBACK = f"{{{MARKUP_COMPATIBILITY_NAMESPACE}}}Fallback"
# Content controls and custom XML wrap ordinary blocks; recurse into them so a
# document that keeps everything inside a control still parses.
CONTAINER_TAGS = {
    _w("sdt"),
    _w("sdtContent"),
    _w("customXml"),
    _w("ins"),
    _w("smartTag"),
}


def _inside_any(node: Any, tags: set[str] | tuple[str, ...]) -> bool:
    parent = node.getparent()
    while parent is not None:
        if parent.tag in tags:
            return True
        parent = parent.getparent()
    return False


def _paragraph_text(paragraph: Any) -> tuple[str, int]:
    """Return the paragraph text and the number of hard page breaks it holds.

    Nested paragraphs (text boxes) are folded in at their position instead of
    being reported twice, which is why the walk covers the whole subtree.
    ``mc:Fallback`` duplicates the same drawing for older readers and tracked
    deletions must not resurface, so both are skipped.
    """
    pieces: list[str] = []
    page_breaks = 0
    for node in paragraph.iter():
        tag = node.tag
        if tag == W_TEXT:
            if _inside_any(node, (MC_FALLBACK, W_DELETED, W_MOVED_FROM)):
                continue
            pieces.append(node.text or "")
        elif tag == W_TAB:
            pieces.append(" ")
        elif tag == W_BREAK:
            break_type = node.get(_w("type"))
            if break_type == "page":
                page_breaks += 1
                pieces.append("\n")
            elif break_type in (None, "textWrapping"):
                pieces.append("\n")
        elif tag == W_LAST_RENDERED_BREAK:
            page_breaks += 1
            pieces.append("\n")
        elif tag == W_PARAGRAPH and node is not paragraph:
            # A text box keeps its own paragraph inside the host paragraph.
            # Break the line so the two do not run together.
            if pieces and not pieces[-1].endswith("\n"):
                pieces.append("\n")
    return "".join(pieces), page_breaks


def _cell_text(cell: Any) -> str:
    """Join one table cell into a single line, keeping its paragraph order."""
    texts = [
        " ".join(_paragraph_text(paragraph)[0].split())
        for paragraph in cell.iter(W_PARAGRAPH)
    ]
    return " ".join(text for text in texts if text)


def _table_rows(table: Any) -> Iterator[str]:
    for row in table.iterchildren(W_ROW):
        cells = [_cell_text(cell) for cell in row.iterchildren(W_CELL)]
        if any(cells):
            yield " | ".join(cells)


def _iter_blocks(container: Any) -> Iterator[tuple[str, Any]]:
    for child in container.iterchildren():
        if child.tag == W_PARAGRAPH:
            yield ("paragraph", child)
        elif child.tag == W_TABLE:
            yield ("table", child)
        elif child.tag in CONTAINER_TAGS:
            yield from _iter_blocks(child)


def _block_lines(container: Any) -> Iterator[tuple[str, int]]:
    """Yield ``(line, page_breaks_after_line)`` in document order."""
    for kind, element in _iter_blocks(container):
        if kind == "paragraph":
            text, page_breaks = _paragraph_text(element)
            line = "\n".join(
                " ".join(part.split()) for part in text.split("\n") if part.strip()
            )
            yield line, page_breaks
            continue

        for row in _table_rows(element):
            # A table row is one line: cells stay side by side so a wide table
            # does not turn into an unreadable stream of short lines.
            yield row, 0


def _to_pages(lines_with_breaks: list[tuple[str, int]]) -> tuple[PageText, ...]:
    """Group lines into logical pages, numbering them only when real breaks exist."""
    saw_break = any(page_breaks for _, page_breaks in lines_with_breaks)
    if not saw_break:
        text = "\n".join(line for line, _ in lines_with_breaks if line)
        return (PageText(page_number=None, text=text),)

    pages: list[list[str]] = [[]]
    for line, page_breaks in lines_with_breaks:
        if line:
            pages[-1].append(line)
        for _ in range(page_breaks):
            pages.append([])
    # Trailing empty pages come from a final page break; drop them so the count
    # matches the content the user can actually see.
    while len(pages) > 1 and not pages[-1]:
        pages.pop()
    return tuple(
        PageText(page_number=number, text="\n".join(lines))
        for number, lines in enumerate(pages, start=1)
    )


class DocxParser:
    """Read every block of a DOCX file, including tables and text boxes."""

    suffixes = frozenset({".docx"})

    def parse(self, file_path: Path) -> ParsedDocument:
        try:
            import docx
        except ImportError as exc:  # pragma: no cover - exercised only without the dependency
            raise RuntimeError("python-docx is required to process DOCX files.") from exc

        try:
            document = docx.Document(str(file_path))
        except Exception as exc:
            logger.warning(
                "docx parsing failed",
                extra={"file": file_path.name, "reason": str(exc)},
            )
            raise CorruptDocumentError("Word 文档解析失败，请确认文件未损坏。") from exc

        pages = _to_pages(list(_block_lines(document.element.body)))
        if not any(page.text.strip() for page in pages):
            raise EmptyDocumentError(NO_TEXT_MESSAGE)
        return ParsedDocument(pages=pages)
