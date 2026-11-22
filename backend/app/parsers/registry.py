"""Suffix based parser lookup.

The upload router resolves a parser before writing anything to disk, so an
unusable file is rejected without touching the filesystem.
"""

from __future__ import annotations

from collections.abc import Sequence
from functools import lru_cache
from pathlib import Path

from app.parsers.base import LegacyFormatError, Parser, UnsupportedDocumentError
from app.parsers.docx import DocxParser
from app.parsers.pdf import PdfParser

# Formats we recognise but cannot read in-process. Rejecting them with a
# specific message beats the baseline behaviour of feeding a .doc to
# python-docx and returning a confusing 500.
LEGACY_FORMAT_HINTS = {
    ".doc": "Legacy .doc files are not supported. Re-save the file as .docx or .pdf.",
}


def default_parsers() -> list[Parser]:
    """Return the parsers a fresh registry starts with."""
    return [PdfParser(), DocxParser()]


class ParserRegistry:
    """Map file suffixes to parsers, case insensitively."""

    def __init__(self, parsers: Sequence[Parser] | None = None) -> None:
        self._parsers: dict[str, Parser] = {}
        for parser in default_parsers() if parsers is None else parsers:
            for suffix in parser.suffixes:
                self._parsers[suffix.lower()] = parser

    @property
    def supported_suffixes(self) -> frozenset[str]:
        return frozenset(self._parsers)

    def resolve(self, filename: str) -> Parser:
        """Return the parser for ``filename`` or raise a typed parse error."""
        suffix = Path(filename).suffix.lower()
        if suffix in LEGACY_FORMAT_HINTS:
            raise LegacyFormatError(LEGACY_FORMAT_HINTS[suffix])

        parser = self._parsers.get(suffix)
        if parser is None:
            allowed = ", ".join(sorted(self._parsers))
            raise UnsupportedDocumentError(f"Unsupported file type. Allowed: {allowed}")
        return parser


@lru_cache
def get_parser_registry() -> ParserRegistry:
    return ParserRegistry()
