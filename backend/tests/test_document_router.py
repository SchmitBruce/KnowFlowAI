from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, object_session

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limiter
from app.db.database import Database, get_db
from app.db.models import Document, User
from app.main import app
from app.parsers.base import CorruptDocumentError
from app.routers import documents
from app.services import document_service, index_queue
from app.services.document_processor import IndexResult
from app.services.document_service import DocumentService


class FakeProcessor:
    """Indexer double that records calls instead of touching ChromaDB."""

    def __init__(self) -> None:
        self.indexed: list[tuple[Path, str, str]] = []
        self.index_owners: list[str] = []
        self.deleted: list[str] = []

    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> IndexResult:
        self.indexed.append((file_path, filename, document_id))
        self.index_owners.append(owner_id)
        return IndexResult(document_id=document_id, page_count=2, chunk_count=3)

    def delete_document_chunks(self, document_id: str) -> None:
        self.deleted.append(document_id)


class CorruptProcessor(FakeProcessor):
    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> IndexResult:
        raise CorruptDocumentError("The PDF file could not be parsed.")


@pytest.fixture
def api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, FakeProcessor, Settings, Path]]:
    settings = Settings(_env_file=None, upload_dir=tmp_path / "uploads")
    processor = FakeProcessor()

    monkeypatch.setattr(documents, "get_settings", lambda: settings)
    monkeypatch.setattr(document_service, "get_document_processor", lambda: processor)

    database = Database(f"sqlite:///{(tmp_path / 'registry.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = User(
        email="owner@example.com",
        password_hash="not-used",
        role="member",
    )
    session.add(user)
    session.commit()
    session.refresh(user)
    rate_limiter.reset()

    def override_get_db() -> Iterator[object]:
        yield session

    # Indexing is queued in production (ADR-005). Draining it inline keeps the
    # request/response assertions deterministic without spinning a real pool.
    # DocumentService resolves the processor through the module attribute, so a
    # test that swaps it after start-up is honoured here too.
    def run_inline(document_id: str) -> bool:
        document = session.get(Document, document_id)
        assert document is not None
        DocumentService(session).index_document(document)
        return True

    monkeypatch.setattr(index_queue, "submit_index_job", run_inline)

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        yield client, processor, settings, settings.upload_dir
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _upload(client: TestClient, name: str = "policy.pdf") -> dict[str, object]:
    response = client.post(
        "/api/documents/upload",
        files={"file": (name, b"%PDF-1.7 fake body", "application/pdf")},
    )
    assert response.status_code == 202, response.text
    return response.json()


def test_upload_registers_document_and_indexes_it(api) -> None:
    client, processor, _, upload_dir = api

    payload = _upload(client)

    document_id = payload["document_id"]
    assert processor.indexed[0][1] == "policy.pdf"
    assert processor.indexed[0][2] == document_id
    assert processor.index_owners[0], "the owner must be handed to the indexer"
    assert list(upload_dir.iterdir())

    listing = client.get("/api/documents").json()
    assert listing["total"] == 1
    record = listing["documents"][0]
    assert record["id"] == document_id
    assert record["status"] == "ready"
    assert record["page_count"] == 2
    assert record["chunk_count"] == 3
    assert record["file_size_bytes"] > 0

    detail = client.get(f"/api/documents/{document_id}")
    assert detail.status_code == 200
    assert detail.json()["filename"] == "policy.pdf"


def test_legacy_list_endpoint_still_works(api) -> None:
    client, _, _, _ = api
    _upload(client)

    legacy = client.get("/api/documents/list")

    assert legacy.status_code == 200
    assert legacy.json()["total"] == 1


def test_list_documents_paginates_and_reports_total(api) -> None:
    client, _, _, _ = api
    document_ids = {
        _upload(client, f"policy-{index}.pdf")["document_id"]
        for index in range(3)
    }

    first_page = client.get("/api/documents?page=1&page_size=2")
    second_page = client.get("/api/documents?page=2&page_size=2")

    assert first_page.status_code == 200
    first_payload = first_page.json()
    assert first_payload["total"] == 3
    assert first_payload["page"] == 1
    assert first_payload["page_size"] == 2
    assert len(first_payload["documents"]) == 2
    assert len(second_page.json()["documents"]) == 1
    returned_ids = {
        *[item["id"] for item in first_payload["documents"]],
        *[item["id"] for item in second_page.json()["documents"]],
    }
    assert returned_ids == document_ids

def test_upload_rejects_legacy_doc_without_creating_a_record(api) -> None:
    client, processor, _, upload_dir = api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("old-report.doc", b"legacy", "application/msword")},
    )

    assert response.status_code == 415
    assert ".docx" in response.json()["detail"]
    assert client.get("/api/documents").json()["total"] == 0
    assert not processor.indexed
    assert not upload_dir.exists() or list(upload_dir.iterdir()) == []


def test_upload_rejects_unknown_extension(api) -> None:
    client, _, _, _ = api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("notes.txt", b"plain text", "text/plain")},
    )

    assert response.status_code == 400
    assert "Unsupported file type" in response.json()["detail"]
    assert client.get("/api/documents").json()["total"] == 0


def test_upload_rejects_mime_mismatch(api) -> None:
    client, processor, _, upload_dir = api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("policy.pdf", b"%PDF-1.7 body", "text/plain")},
    )

    assert response.status_code == 415
    assert client.get("/api/documents").json()["total"] == 0
    assert not processor.indexed
    assert not upload_dir.exists() or list(upload_dir.iterdir()) == []


def test_upload_rejects_forged_content_signature(api) -> None:
    client, processor, _, upload_dir = api

    response = client.post(
        "/api/documents/upload",
        files={"file": ("policy.pdf", b"not a pdf", "application/pdf")},
    )

    assert response.status_code == 415
    assert "does not match" in response.json()["detail"]
    assert not processor.indexed
    assert not upload_dir.exists() or list(upload_dir.iterdir()) == []


def test_upload_uses_only_the_basename_from_a_path_traversal_filename(api) -> None:
    client, _, _, upload_dir = api

    payload = _upload(client, "../../outside.pdf")

    assert payload["filename"] == "outside.pdf"
    assert len(list(upload_dir.iterdir())) == 1
    assert not (upload_dir.parent / "outside.pdf").exists()


def test_upload_is_rate_limited_per_user(api) -> None:
    client, _, settings, _ = api
    settings.upload_rate_limit_per_minute = 1

    first = _upload(client, "first.pdf")
    second = client.post(
        "/api/documents/upload",
        files={"file": ("second.pdf", b"%PDF-1.7 body", "application/pdf")},
    )

    assert first["document_id"]
    assert second.status_code == 429
    assert "Retry-After" in second.headers


def test_upload_marks_record_failed_when_file_is_too_large(api) -> None:
    client, _, settings, upload_dir = api
    settings.max_upload_size_mb = 1

    response = client.post(
        "/api/documents/upload",
        files={
            "file": (
                "large.pdf",
                b"%PDF-" + b"x" * (1024 * 1024 + 1),
                "application/pdf",
            )
        },
    )

    assert response.status_code == 413
    records = client.get("/api/documents").json()["documents"]
    assert len(records) == 1
    assert records[0]["status"] == "failed"
    assert "too large" in (records[0]["error_message"] or "").lower()
    assert list(upload_dir.iterdir()) == []


def test_upload_marks_record_failed_when_the_file_is_corrupt(api, monkeypatch) -> None:
    client, _, _, upload_dir = api
    monkeypatch.setattr(document_service, "get_document_processor", lambda: CorruptProcessor())

    response = client.post(
        "/api/documents/upload",
        files={"file": ("broken.pdf", b"%PDF-1.7 broken", "application/pdf")},
    )

    # A parse failure is only knowable after indexing, so it no longer fails the
    # upload request; it lands on the row the sidebar already renders (ADR-005).
    assert response.status_code == 202
    assert response.json()["status"] == "failed"
    records = client.get("/api/documents").json()["documents"]
    assert records[0]["status"] == "failed"
    assert "could not be parsed" in (records[0]["error_message"] or "")
    # The stored file is kept on purpose so the user can delete or re-upload it;
    # it is behind auth, size caps and the upload rate limit.
    assert len(list(upload_dir.iterdir())) == 1


def test_delete_removes_chunks_file_and_record(api) -> None:
    client, processor, _, upload_dir = api
    document_id = _upload(client)["document_id"]
    assert list(upload_dir.iterdir())

    response = client.delete(f"/api/documents/{document_id}")

    assert response.status_code == 204
    assert processor.deleted == [document_id]
    assert list(upload_dir.iterdir()) == []
    assert client.get("/api/documents").json()["total"] == 0
    assert client.get(f"/api/documents/{document_id}").status_code == 404
    assert client.delete(f"/api/documents/{document_id}").status_code == 404


def test_reindex_rebuilds_chunks_for_the_same_document(api) -> None:
    client, processor, _, _ = api
    document_id = _upload(client)["document_id"]

    response = client.post(f"/api/documents/{document_id}/reindex")

    assert response.status_code == 202
    assert response.json()["status"] == "ready"
    assert processor.deleted == [document_id]
    assert [entry[2] for entry in processor.indexed] == [document_id, document_id]


def test_reindex_reports_missing_file(api) -> None:
    client, _, _, upload_dir = api
    document_id = _upload(client)["document_id"]
    for path in upload_dir.iterdir():
        path.unlink()

    response = client.post(f"/api/documents/{document_id}/reindex")

    assert response.status_code == 409
    record = client.get(f"/api/documents/{document_id}").json()
    assert record["status"] == "failed"
    assert "missing" in (record["error_message"] or "")


def test_upload_answers_before_indexing_runs(api, monkeypatch) -> None:
    client, processor, _, _ = api
    queued: list[str] = []

    def queue_only(document_id: str) -> bool:
        queued.append(document_id)
        return True

    monkeypatch.setattr(index_queue, "submit_index_job", queue_only)

    payload = _upload(client)

    assert payload["status"] == "processing"
    assert queued == [payload["document_id"]]
    assert processor.indexed == []
    detail = client.get(f"/api/documents/{payload['document_id']}").json()
    assert detail["status"] == "processing"


def test_reindex_is_rejected_while_indexing(api, monkeypatch) -> None:
    client, _, _, _ = api
    monkeypatch.setattr(index_queue, "submit_index_job", lambda document_id: True)
    document_id = _upload(client)["document_id"]

    response = client.post(f"/api/documents/{document_id}/reindex")

    assert response.status_code == 409
    assert "already being indexed" in response.json()["detail"]


def test_delete_is_rejected_while_indexing(api, monkeypatch) -> None:
    """Deleting mid-index would let the job rewrite the chunks it just removed."""
    client, _, _, _ = api
    monkeypatch.setattr(index_queue, "submit_index_job", lambda document_id: True)
    document_id = _upload(client)["document_id"]

    response = client.delete(f"/api/documents/{document_id}")

    assert response.status_code == 409
    assert "still being indexed" in response.json()["detail"]
    assert client.get(f"/api/documents/{document_id}").json()["status"] == "processing"



def test_upload_reports_503_when_the_queue_is_shut_down(api, monkeypatch) -> None:
    client, _, _, _ = api

    def refuse(document_id: str) -> bool:
        raise RuntimeError("The index queue is shut down.")

    monkeypatch.setattr(index_queue, "submit_index_job", refuse)

    response = client.post(
        "/api/documents/upload",
        files={"file": ("policy.pdf", b"%PDF-1.7 body", "application/pdf")},
    )

    assert response.status_code == 503
    record = client.get("/api/documents").json()["documents"][0]
    assert record["status"] == "failed"
    assert "unavailable" in (record["error_message"] or "").lower()


def test_unknown_document_returns_404(api) -> None:
    client, _, _, _ = api

    assert client.get("/api/documents/missing").status_code == 404
    assert client.delete("/api/documents/missing").status_code == 404
    assert client.post("/api/documents/missing/reindex").status_code == 404


def test_user_cannot_access_another_users_document(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)["document_id"]
    owner = app.dependency_overrides[get_current_user]()
    session = object_session(owner)
    assert isinstance(session, Session)
    intruder = User(
        email="intruder@example.com",
        password_hash="not-used",
        role="member",
    )
    session.add(intruder)
    session.commit()
    app.dependency_overrides[get_current_user] = lambda: intruder

    listing = client.get("/api/documents")
    detail = client.get(f"/api/documents/{document_id}")
    delete = client.delete(f"/api/documents/{document_id}")
    reindex = client.post(f"/api/documents/{document_id}/reindex")

    assert listing.status_code == 200
    assert listing.json()["total"] == 0
    assert detail.status_code == 404
    assert delete.status_code == 404
    assert reindex.status_code == 404
