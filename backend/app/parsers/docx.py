"""DOCX parsing with python-docx.

The DOCX format stores no pagination, so page numbers stay unknown instead of
being reported as page 1. Citations for Word documents therefore omit the page
field (DEVELOPMENT_PLAN 5.1, P1-02).
"""

from __future__ import annotations

import logging
from pathlib import Path

from app.parsers.base import (
    NO_TEXT_MESSAGE,
    CorruptDocumentError,
    EmptyDocumentError,
    PageText,
    ParsedDocument,
)

logger = logging.getLogger(__name__)


class DocxParser:
    """Read paragraph text from a DOCX file as a single unpaginated page."""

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
            raise CorruptDocumentError("The DOCX file could not be parsed.") from exc

        text = "\n".join(paragraph.text for paragraph in document.paragraphs)
        if not text.strip():
            raise EmptyDocumentError(NO_TEXT_MESSAGE)
        return ParsedDocument(pages=(PageText(page_number=None, text=text),))
