from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.parsers.base import CorruptDocumentError, EmptyDocumentError
from app.routers import documents


class FakeProcessor:
    def __init__(self, expected_upload_dir: Path) -> None:
        self.expected_upload_dir = expected_upload_dir
        self.received_paths: list[Path] = []

    def process_document(self, file_path: Path, filename: str) -> str:
        self.received_paths.append(file_path)
        assert file_path.parent == self.expected_upload_dir
        assert file_path.read_bytes() == b"test document"
        return "document-1"


class FailingProcessor:
    def __init__(self, error: Exception) -> None:
        self.error = error

    def process_document(self, file_path: Path, filename: str) -> str:
        raise self.error


def test_upload_uses_configured_upload_directory(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path)
    processor = FakeProcessor(tmp_path)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents, "get_document_processor", lambda: processor)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("sample.pdf", b"test document", "application/pdf")},
    )

    assert response.status_code == 200
    assert response.json()["document_id"] == "document-1"
    assert processor.received_paths


def test_upload_rejects_files_over_configured_limit(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path, max_upload_size_mb=1)
    processor = FakeProcessor(tmp_path)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents, "get_document_processor", lambda: processor)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("large.pdf", b"x" * (1024 * 1024 + 1), "application/pdf")},
    )

    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


def test_upload_rejects_legacy_doc_before_writing_to_disk(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("old-report.doc", b"legacy", "application/msword")},
    )

    assert response.status_code == 415
    assert ".docx" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_upload_rejects_unknown_extension_with_readable_message(
    monkeypatch,
    tmp_path: Path,
) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path)
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_upload_reports_corrupt_document_and_cleans_up(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path)
    processor = FailingProcessor(CorruptDocumentError("The PDF file could not be parsed."))
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents, "get_document_processor", lambda: processor)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7 broken", "application/pdf")},
    )

    assert response.status_code == 422
    assert "could not be parsed" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []


def test_upload_reports_empty_document_and_cleans_up(monkeypatch, tmp_path: Path) -> None:
    settings = Settings(_env_file=None, upload_dir=tmp_path)
    processor = FailingProcessor(
        EmptyDocumentError("The uploaded document contains no extractable text.")
    )
    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(documents, "get_document_processor", lambda: processor)
    client = TestClient(app)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("blank.pdf", b"%PDF-1.7 blank", "application/pdf")},
    )

    assert response.status_code == 400
    assert "no extractable text" in response.json()["detail"]
    assert list(tmp_path.iterdir()) == []
