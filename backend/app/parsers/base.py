"""Parser contracts shared by every document format.

Page numbers must come from the parser. Downstream chunking and retrieval are
not allowed to guess them from text snippets, because a guessed page silently
breaks every citation the product shows a user (DEVELOPMENT_PLAN 5.1, P1-02).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

NO_TEXT_MESSAGE = "文档中没有可提取的文字内容。"


class DocumentParseError(ValueError):
    """Base class for every failure raised while reading an uploaded file.

    Derives from ``ValueError`` so existing callers that only catch value
    errors keep working during the migration to typed parse failures.
    """


class UnsupportedDocumentError(DocumentParseError):
    """No parser is registered for this file suffix."""


class LegacyFormatError(UnsupportedDocumentError):
    """The format is recognised but needs an external converter (legacy .doc)."""


class CorruptDocumentError(DocumentParseError):
    """The file claims a supported format but cannot be decoded."""


class EmptyDocumentError(DocumentParseError):
    """The file decoded successfully but holds no extractable text."""


@dataclass(frozen=True)
class PageText:
    """One page of extracted text.

    ``page_number`` is ``None`` only for formats that genuinely carry no
    pagination, such as a Word document without a single explicit page break.
    Callers must treat that as unknown and never as page 1. DOCX files that do
    contain page breaks report the logical page number the break defines.
    """

    page_number: int | None
    text: str


@dataclass(frozen=True)
class ParsedDocument:
    """Parse result: the pages in file order, blanks included.

    Blank pages are kept so that page numbers stay aligned with the physical
    document even when a page holds no text.
    """

    pages: tuple[PageText, ...]

    @property
    def full_text(self) -> str:
        return "\n\n".join(page.text for page in self.pages if page.text.strip())

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def has_page_numbers(self) -> bool:
        """True only when every page carries a real page number."""
        return bool(self.pages) and all(page.page_number is not None for page in self.pages)


class Parser(Protocol):
    """A format specific reader that returns page level text."""

    suffixes: frozenset[str]

    def parse(self, file_path: Path) -> ParsedDocument:
        """Read ``file_path`` and return its pages in file order."""
        ...
