"""PPTX parsing with python-pptx.

One slide is one page: the slide index is a real address the user can point at,
so slide numbers are used as page numbers. Only text the presenter put on the
slide is read (text frames, tables, grouped shapes); speaker notes are left out
because they are not part of what the audience saw.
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

CORRUPT_MESSAGE = "PPT 文件解析失败，请确认文件未损坏。"


def _text_frame_lines(shape: Any) -> list[str]:
    lines: list[str] = []
    for paragraph in shape.text_frame.paragraphs:
        # Runs can be split by formatting; concatenating them rebuilds the
        # sentence the presenter actually typed.
        text = "".join(run.text for run in paragraph.runs) or paragraph.text
        text = " ".join(text.split())
        if text:
            lines.append(text)
    return lines


def _table_lines(shape: Any) -> list[str]:
    lines: list[str] = []
    for row in shape.table.rows:
        cells = [" ".join(cell.text.split()) for cell in row.cells]
        if any(cells):
            lines.append(" | ".join(cells))
    return lines


def _shape_lines(shapes: Any, group_type: Any) -> Iterator[str]:
    for shape in shapes:
        try:
            if shape.shape_type == group_type:
                yield from _shape_lines(shape.shapes, group_type)
                continue
        except Exception:  # pragma: no cover - malformed shape metadata
            logger.debug("could not read the shape type of a slide element")

        if getattr(shape, "has_text_frame", False):
            yield from _text_frame_lines(shape)
        elif getattr(shape, "has_table", False):
            yield from _table_lines(shape)


class PptxParser:
    """Read the on-slide text of every slide, keeping the slide number."""

    suffixes = frozenset({".pptx"})

    def parse(self, file_path: Path) -> ParsedDocument:
        try:
            from pptx import Presentation
            from pptx.enum.shapes import MSO_SHAPE_TYPE
        except ImportError as exc:  # pragma: no cover - exercised only without the dependency
            raise RuntimeError("python-pptx is required to process PPTX files.") from exc

        try:
            presentation = Presentation(str(file_path))
        except Exception as exc:
            logger.warning(
                "pptx parsing failed",
                extra={"file": file_path.name, "reason": str(exc)},
            )
            raise CorruptDocumentError(CORRUPT_MESSAGE) from exc

        pages = tuple(
            PageText(
                page_number=number,
                text="\n".join(_shape_lines(slide.shapes, MSO_SHAPE_TYPE.GROUP)),
            )
            for number, slide in enumerate(presentation.slides, start=1)
        )

        if not any(page.text.strip() for page in pages):
            raise EmptyDocumentError(NO_TEXT_MESSAGE)
        return ParsedDocument(pages=pages)
