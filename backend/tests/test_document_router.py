from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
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
