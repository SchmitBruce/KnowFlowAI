from collections.abc import Callable
from pathlib import Path

import pytest

from app.parsers.base import (
    CorruptDocumentError,
    EmptyDocumentError,
    LegacyFormatError,
    UnsupportedDocumentError,
)
from app.parsers.docx import DocxParser
from app.parsers.pdf import PdfParser
from app.parsers.registry import ParserRegistry

FileFactory = Callable[..., Path]


def test_pdf_parser_keeps_physical_page_numbers(make_pdf: FileFactory) -> None:
    pdf_path = make_pdf(
        [
            "Alpha section on the first page.",
            "Beta section on the second page.",
            "Gamma section on the third page.",
        ]
    )

    parsed = PdfParser().parse(pdf_path)

    assert parsed.page_count == 3
    assert [page.page_number for page in parsed.pages] == [1, 2, 3]
    assert "Beta section" in parsed.pages[1].text
    assert parsed.has_page_numbers is True


def test_pdf_parser_keeps_blank_pages_aligned(make_pdf: FileFactory) -> None:
    pdf_path = make_pdf(["Only page one has text.", "", "Page three is back."])

    parsed = PdfParser().parse(pdf_path)

    assert [page.page_number for page in parsed.pages] == [1, 2, 3]
    assert parsed.pages[1].text.strip() == ""
    assert "Page three" in parsed.pages[2].text


def test_pdf_parser_rejects_bytes_that_are_not_a_pdf(tmp_path: Path) -> None:
    fake = tmp_path / "fake.pdf"
    fake.write_bytes(b"this is not a pdf at all")

    with pytest.raises(CorruptDocumentError):
        PdfParser().parse(fake)


def test_pdf_parser_rejects_pdf_without_text(make_pdf: FileFactory) -> None:
    pdf_path = make_pdf(["", ""])

    with pytest.raises(EmptyDocumentError, match="no extractable text"):
        PdfParser().parse(pdf_path)


def test_docx_parser_reports_unknown_pages(make_docx: FileFactory) -> None:
    docx_path = make_docx(
        ["Release checklist", "Every release must pass the gate."]
    )

    parsed = DocxParser().parse(docx_path)

    assert parsed.page_count == 1
    assert parsed.pages[0].page_number is None
    assert parsed.has_page_numbers is False
    assert "Release checklist" in parsed.full_text


def test_docx_parser_rejects_bytes_that_are_not_a_docx(tmp_path: Path) -> None:
    fake = tmp_path / "fake.docx"
    fake.write_bytes(b"%PDF-1.7 not a word file")

    with pytest.raises(CorruptDocumentError):
        DocxParser().parse(fake)


def test_registry_resolves_supported_suffixes_case_insensitively() -> None:
    registry = ParserRegistry()

    assert isinstance(registry.resolve("REPORT.PDF"), PdfParser)
    assert isinstance(registry.resolve("notes.docx"), DocxParser)
    assert registry.supported_suffixes == frozenset({".pdf", ".docx"})


def test_registry_rejects_legacy_doc_with_actionable_message() -> None:
    with pytest.raises(LegacyFormatError, match="docx"):
        ParserRegistry().resolve("old-report.doc")


def test_registry_rejects_unknown_suffix() -> None:
    with pytest.raises(UnsupportedDocumentError) as excinfo:
        ParserRegistry().resolve("notes.txt")

    assert "Allowed: .docx, .pdf" in str(excinfo.value)
