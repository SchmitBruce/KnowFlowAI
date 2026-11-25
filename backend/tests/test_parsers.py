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
from app.parsers.pptx import PptxParser
from app.parsers.registry import ParserRegistry

FileFactory = Callable[..., Path]
PptxFactory = Callable[..., Path]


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

    with pytest.raises(EmptyDocumentError, match="可提取的文字"):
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


def test_docx_parser_reads_every_page_and_table(tmp_path: Path) -> None:
    """Regression for KF-009: only the first page used to come back."""
    docx = pytest.importorskip("docx")
    target = tmp_path / "handbook.docx"
    document = docx.Document()
    document.add_paragraph("第一章 总则")
    document.add_paragraph("本规范适用于所有部门。")
    table = document.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "条款"
    table.cell(0, 1).text = "说明"
    table.cell(1, 0).text = "A-1"
    table.cell(1, 1).text = "必须留存审计日志"
    document.add_page_break()
    document.add_paragraph("第二章 审计要求")
    second_table = document.add_table(rows=1, cols=2)
    second_table.cell(0, 0).text = "周期"
    second_table.cell(0, 1).text = "每季度"
    document.add_page_break()
    document.add_paragraph("第三章 附则")
    document.save(target)

    parsed = DocxParser().parse(target)

    assert parsed.page_count == 3
    assert [page.page_number for page in parsed.pages] == [1, 2, 3]
    assert parsed.has_page_numbers is True
    assert "第一章 总则" in parsed.pages[0].text
    assert "必须留存审计日志" in parsed.pages[0].text
    assert "第二章 审计要求" in parsed.pages[1].text
    assert "每季度" in parsed.pages[1].text
    assert "第三章 附则" in parsed.pages[2].text


def test_docx_parser_reads_text_inside_a_text_box(tmp_path: Path) -> None:
    docx = pytest.importorskip("docx")
    parse_xml = pytest.importorskip("docx.oxml").parse_xml
    target = tmp_path / "textbox.docx"
    document = docx.Document()
    document.add_paragraph("封面标题")
    document.element.body.insert(
        0,
        parse_xml(
            '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
            ' xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"'
            ' xmlns:wps="http://schemas.microsoft.com/office/word/2010/wordprocessingShape">'
            "<w:r><w:t>正文行</w:t></w:r>"
            '<w:r><mc:AlternateContent><mc:Choice Requires="wps"><w:drawing><wps:txbx>'
            "<w:txbxContent><w:p><w:r><w:t>文本框内容</w:t></w:r></w:p></w:txbxContent>"
            "</wps:txbx></w:drawing></mc:Choice><mc:Fallback><w:pict><w:txbxContent>"
            "<w:p><w:r><w:t>文本框内容</w:t></w:r></w:p></w:txbxContent></w:pict>"
            "</mc:Fallback></mc:AlternateContent></w:r></w:p>"
        ),
    )
    document.save(target)

    parsed = DocxParser().parse(target)

    assert "文本框内容" in parsed.full_text
    # mc:Fallback repeats the drawing for older readers; it must not duplicate.
    assert parsed.full_text.count("文本框内容") == 1


def test_docx_parser_rejects_bytes_that_are_not_a_docx(tmp_path: Path) -> None:
    fake = tmp_path / "fake.docx"
    fake.write_bytes(b"%PDF-1.7 not a word file")

    with pytest.raises(CorruptDocumentError):
        DocxParser().parse(fake)


def test_pptx_parser_keeps_one_page_per_slide(make_pptx: PptxFactory) -> None:
    pptx_path = make_pptx(
        [
            ["季度回顾", "收入同比增长 18%"],
            ["下一步计划", "扩展华东区域"],
            [""],
        ]
    )

    parsed = PptxParser().parse(pptx_path)

    assert parsed.page_count == 3
    assert [page.page_number for page in parsed.pages] == [1, 2, 3]
    assert "收入同比增长 18%" in parsed.pages[0].text
    assert "扩展华东区域" in parsed.pages[1].text
    assert parsed.pages[2].text.strip() == ""


def test_pptx_parser_rejects_presentation_without_text(make_pptx: PptxFactory) -> None:
    pptx_path = make_pptx([[""]])

    with pytest.raises(EmptyDocumentError, match="可提取的文字"):
        PptxParser().parse(pptx_path)


def test_pptx_parser_rejects_bytes_that_are_not_a_pptx(tmp_path: Path) -> None:
    fake = tmp_path / "fake.pptx"
    fake.write_bytes(b"not a presentation")

    with pytest.raises(CorruptDocumentError):
        PptxParser().parse(fake)


def test_registry_resolves_supported_suffixes_case_insensitively() -> None:
    registry = ParserRegistry()

    assert isinstance(registry.resolve("REPORT.PDF"), PdfParser)
    assert isinstance(registry.resolve("notes.docx"), DocxParser)
    assert isinstance(registry.resolve("deck.pptx"), PptxParser)
    assert registry.supported_suffixes == frozenset({".pdf", ".docx", ".pptx"})


def test_registry_rejects_legacy_formats_with_actionable_message() -> None:
    registry = ParserRegistry()

    with pytest.raises(LegacyFormatError, match="docx"):
        registry.resolve("old-report.doc")
    with pytest.raises(LegacyFormatError, match="pptx"):
        registry.resolve("old-deck.ppt")


def test_registry_rejects_unknown_suffix() -> None:
    with pytest.raises(UnsupportedDocumentError) as excinfo:
        ParserRegistry().resolve("notes.txt")

    assert "当前支持：.docx, .pdf, .pptx" in str(excinfo.value)
