"""PDF parsing with PyMuPDF.

PyMuPDF is the only PDF backend. The baseline carried a PyPDF2 fallback that
was never installed, so it silently produced no text; one backend keeps the
extraction behaviour testable (DEVELOPMENT_PLAN 5.1, P1-01).
"""

from __future__ import annotations

import logging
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

# Short standalone numbers are printed page numbers in headers or footers.
# They carry no retrieval meaning and pollute embeddings, so they are dropped.
PAGE_NOISE_MAX_DIGITS = 3


def load_pymupdf() -> Any:
    """Import PyMuPDF lazily so the rest of the app imports without it."""
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover - exercised only without the dependency
        raise RuntimeError("PyMuPDF is required to process PDF files.") from exc
    return pymupdf


def clean_page_text(raw_text: str) -> str:
    """Remove printed page numbers while keeping the page content order."""
    kept_lines = [
        line
        for line in raw_text.split("\n")
        if not (line.strip().isdigit() and len(line.strip()) <= PAGE_NOISE_MAX_DIGITS)
    ]
    # PyMuPDF terminates every page with a newline; drop it so stored chunk
    # text does not carry a trailing blank line into embeddings and citations.
    return "\n".join(kept_lines).rstrip()


class PdfParser:
    """Read a PDF and keep the physical page number of every page."""

    suffixes = frozenset({".pdf"})

    def parse(self, file_path: Path) -> ParsedDocument:
        pymupdf = load_pymupdf()
        try:
            with pymupdf.open(file_path) as document:
                pages = tuple(
                    PageText(
                        page_number=page_number,
                        text=clean_page_text(page.get_text("text")),
                    )
                    for page_number, page in enumerate(document, start=1)
                )
        except Exception as exc:
            logger.warning(
                "pdf parsing failed",
                extra={"file": file_path.name, "reason": str(exc)},
            )
            raise CorruptDocumentError("The PDF file could not be parsed.") from exc

        if not any(page.text.strip() for page in pages):
            raise EmptyDocumentError(NO_TEXT_MESSAGE)
        return ParsedDocument(pages=pages)
