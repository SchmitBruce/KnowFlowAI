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
