"""Shared fixtures for backend tests."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from pathlib import Path

import pytest


@pytest.fixture
def make_pdf(tmp_path: Path) -> Callable[..., Path]:
    """Build a real PDF with one page per supplied text block."""

    def _build(page_texts: Sequence[str], name: str = "sample.pdf") -> Path:
        pymupdf = pytest.importorskip("pymupdf")
        target = tmp_path / name
        document = pymupdf.open()
        for text in page_texts:
            page = document.new_page()
            if text:
                page.insert_textbox(pymupdf.Rect(72, 72, 540, 720), text, fontsize=11)
        document.save(target)
        document.close()
        return target

    return _build


@pytest.fixture
def make_docx(tmp_path: Path) -> Callable[..., Path]:
    """Build a real DOCX with one paragraph per supplied text block."""

    def _build(paragraphs: Sequence[str], name: str = "sample.docx") -> Path:
        docx = pytest.importorskip("docx")
        target = tmp_path / name
        document = docx.Document()
        for paragraph in paragraphs:
            document.add_paragraph(paragraph)
        document.save(target)
        return target

    return _build


@pytest.fixture
def make_pptx(tmp_path: Path) -> Callable[..., Path]:
    """Build a real PPTX with one text box per supplied slide."""

    def _build(slides: Sequence[Sequence[str]], name: str = "sample.pptx") -> Path:
        pptx = pytest.importorskip("pptx")
        from pptx.util import Inches

        target = tmp_path / name
        presentation = pptx.Presentation()
        blank_layout = presentation.slide_layouts[6]
        for lines in slides:
            slide = presentation.slides.add_slide(blank_layout)
            if not lines:
                continue
            frame = slide.shapes.add_textbox(
                Inches(1), Inches(1), Inches(6), Inches(4)
            ).text_frame
            frame.text = lines[0]
            for line in lines[1:]:
                frame.add_paragraph().text = line
        presentation.save(target)
        return target

    return _build
