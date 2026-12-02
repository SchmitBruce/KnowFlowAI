"""T3 reader-mode preview: full text, blank pages and page-number metadata."""

from __future__ import annotations

import io
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limiter
from app.db.database import Database, get_db
from app.db.models import Document, User
from app.main import app
from app.routers import documents
from app.services import document_service, index_queue
from app.services.document_processor import IndexResult
from app.services.document_service import DocumentService

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PPTX_MIME = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


class FakeProcessor:
    """Indexer double that marks the document ready without touching ChromaDB."""

    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> IndexResult:
        return IndexResult(document_id=document_id, page_count=2, chunk_count=3)

    def delete_document_chunks(self, document_id: str) -> None:
        return None


@pytest.fixture
def api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, upload_dir=tmp_path / "uploads")
    processor = FakeProcessor()

    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(document_service, "get_document_processor", lambda: processor)

    database = Database(f"sqlite:///{(tmp_path / 'registry.db').as_posix()}")
    database.create_all()
    session = database.session()
    owner = User(email="owner@example.com", password_hash="not-used", role="member")
    session.add(owner)
    session.commit()
    session.refresh(owner)
    rate_limiter.reset()

    def override_get_db() -> Iterator[Session]:
        yield session

    def run_inline(document_id: str) -> bool:
        document = session.get(Document, document_id)
        assert document is not None
        DocumentService(session).index_document(document)
        return True

    monkeypatch.setattr(index_queue, "submit_index_job", run_inline)
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _docx_bytes(pages: Sequence[Sequence[str]]) -> bytes:
    """Build a DOCX with an explicit page break between each supplied page."""
    docx = pytest.importorskip("docx")
    buffer = io.BytesIO()
    document = docx.Document()
    for index, lines in enumerate(pages):
        if index:
            document.add_page_break()
        for line in lines:
            document.add_paragraph(line)
    document.save(buffer)
    return buffer.getvalue()


def _pptx_bytes(slides: Sequence[Sequence[str]]) -> bytes:
    pptx = pytest.importorskip("pptx")
    from pptx.util import Inches

    buffer = io.BytesIO()
    presentation = pptx.Presentation()
    for lines in slides:
        slide = presentation.slides.add_slide(presentation.slide_layouts[6])
        if not lines:
            continue
        frame = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(6), Inches(4)).text_frame
        frame.text = lines[0]
        for line in lines[1:]:
            frame.add_paragraph().text = line
    presentation.save(buffer)
    return buffer.getvalue()


def _upload(client: TestClient, name: str, data: bytes, mime: str) -> str:
    response = client.post(
        "/api/documents/upload",
        files={"file": (name, data, mime)},
    )
    assert response.status_code == 202, response.text
    return str(response.json()["document_id"])


def _preview(client: TestClient, document_id: str, **params: str) -> dict:
    response = client.get(f"/api/documents/{document_id}/preview", params=params)
    assert response.status_code == 200, response.text
    return response.json()


LONG_PAGE_TEXT = [f"P{number}-" + "A" * 9_000 for number in (1, 2, 3)]


def test_reader_mode_returns_every_page_without_truncation(api: TestClient) -> None:
    document_id = _upload(
        api,
        "long.docx",
        _docx_bytes([[text] for text in LONG_PAGE_TEXT]),
        DOCX_MIME,
    )

    body = _preview(api, document_id, mode="reader")

    assert body["truncated"] is False
    assert body["page_count"] == 3
    assert [page["page_number"] for page in body["pages"]] == [1, 2, 3]
    assert sum(len(page["text"]) for page in body["pages"]) == sum(
        len(text) for text in LONG_PAGE_TEXT
    )
    for page, expected in zip(body["pages"], LONG_PAGE_TEXT, strict=True):
        assert page["text"] == expected


def test_preview_mode_keeps_the_character_cap(api: TestClient) -> None:
    document_id = _upload(
        api,
        "long.docx",
        _docx_bytes([[text] for text in LONG_PAGE_TEXT]),
        DOCX_MIME,
    )

    body = _preview(api, document_id)

    assert body["truncated"] is True
    assert body["file_type"] == "docx"
    assert body["has_page_numbers"] is True
    assert sum(len(page["text"]) for page in body["pages"]) <= (documents.PREVIEW_MAX_CHARS + 1)
    # The last page is cut at the cap, not returned in full.
    assert body["pages"][-1]["text"].endswith("…")
    assert len(body["pages"][-1]["text"]) < len(LONG_PAGE_TEXT[-1])


def test_reader_mode_keeps_blank_pages_aligned(api: TestClient, make_pdf) -> None:
    pdf_path = make_pdf(
        ["First page body.", "", "Third page body."],
        name="blank.pdf",
    )
    document_id = _upload(api, "blank.pdf", pdf_path.read_bytes(), "application/pdf")

    body = _preview(api, document_id, mode="reader")

    assert body["file_type"] == "pdf"
    assert body["has_page_numbers"] is True
    assert body["truncated"] is False
    assert body["page_count"] == 3
    assert [page["page_number"] for page in body["pages"]] == [1, 2, 3]
    assert body["pages"][1]["text"].strip() == ""
    assert "Third page body" in body["pages"][2]["text"]


def test_reader_mode_reports_paginated_docx(api: TestClient) -> None:
    document_id = _upload(
        api,
        "chapters.docx",
        _docx_bytes([["第一章 总则"], ["第二章 附则"]]),
        DOCX_MIME,
    )

    body = _preview(api, document_id, mode="reader")

    assert body["file_type"] == "docx"
    assert body["has_page_numbers"] is True
    assert body["page_count"] == 2
    assert [page["page_number"] for page in body["pages"]] == [1, 2]


def test_reader_mode_reports_streamed_docx(api: TestClient) -> None:
    document_id = _upload(
        api,
        "stream.docx",
        _docx_bytes([["一整篇没有分页符的正文", "第二段仍然在同一页。"]]),
        DOCX_MIME,
    )

    body = _preview(api, document_id, mode="reader")

    assert body["file_type"] == "docx"
    assert body["has_page_numbers"] is False
    assert body["page_count"] == 1
    assert body["pages"][0]["page_number"] is None


def test_reader_mode_reports_pptx_slide_pages(api: TestClient) -> None:
    document_id = _upload(
        api,
        "deck.pptx",
        _pptx_bytes([["第一页"], ["第二页"]]),
        PPTX_MIME,
    )

    body = _preview(api, document_id, mode="reader")

    assert body["file_type"] == "pptx"
    assert body["has_page_numbers"] is True
    assert body["page_count"] == 2
    assert [page["page_number"] for page in body["pages"]] == [1, 2]
