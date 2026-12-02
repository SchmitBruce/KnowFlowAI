"""T2 knowledge-base metadata, filtering and original-file streaming."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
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


class FakeProcessor:
    """Indexer double that records calls instead of touching ChromaDB."""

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
) -> Iterator[tuple[TestClient, Session, User, Path]]:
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
        yield client, session, owner, settings.upload_dir
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _upload(client: TestClient, name: str = "policy.pdf") -> str:
    response = client.post(
        "/api/documents/upload",
        files={"file": (name, b"%PDF-1.7 fake body", "application/pdf")},
    )
    assert response.status_code == 202, response.text
    return str(response.json()["document_id"])


def _set_summary(
    session: Session,
    document_id: str,
    *,
    full_summary: str,
    insights: list[dict[str, object]] | None = None,
) -> None:
    document = session.get(Document, document_id)
    assert document is not None
    document.full_summary = full_summary
    document.key_insights_json = json.dumps(insights or [], ensure_ascii=False)
    document.summary_updated_at = datetime.now(UTC)
    session.commit()


def test_patch_updates_category_and_tags_with_normalization(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)

    response = client.patch(
        f"/api/documents/{document_id}",
        json={
            "category": "  课程讲义  ",
            "tags": ["AI", "ai", "  ", " 机器学习 ", "AI"],
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["category"] == "课程讲义"
    assert body["tags"] == ["AI", "机器学习"]
    listed = client.get("/api/documents").json()["documents"][0]
    assert listed["category"] == "课程讲义"
    assert listed["tags"] == ["AI", "机器学习"]


def test_patch_only_writes_present_fields_and_can_clear(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)
    client.patch(
        f"/api/documents/{document_id}",
        json={"category": "技术文档", "tags": ["API"]},
    )

    tags_only = client.patch(f"/api/documents/{document_id}", json={"tags": ["API"]})
    assert tags_only.json()["category"] == "技术文档"

    cleared = client.patch(f"/api/documents/{document_id}", json={"category": ""})
    assert cleared.status_code == 200
    assert cleared.json()["category"] is None
    assert cleared.json()["tags"] == ["API"]


def test_patch_rejects_overlong_category_and_tags(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)

    overlong_category = client.patch(
        f"/api/documents/{document_id}", json={"category": "x" * 25}
    )
    assert overlong_category.status_code == 422

    overlong_tag = client.patch(
        f"/api/documents/{document_id}", json={"tags": ["x" * 25]}
    )
    assert overlong_tag.status_code == 422

    too_many_tags = client.patch(
        f"/api/documents/{document_id}",
        json={"tags": [f"tag-{index}" for index in range(11)]},
    )
    assert too_many_tags.status_code == 422


def test_patch_unknown_document_answers_404(api) -> None:
    client, _, _, _ = api

    response = client.patch("/api/documents/missing", json={"category": "课程讲义"})

    assert response.status_code == 404


def test_rename_category_merges_documents(api) -> None:
    client, _, _, _ = api
    first = _upload(client, "first.pdf")
    second = _upload(client, "second.pdf")
    third = _upload(client, "third.pdf")
    client.patch(f"/api/documents/{first}", json={"category": "旧分类"})
    client.patch(f"/api/documents/{second}", json={"category": "旧分类"})
    client.patch(f"/api/documents/{third}", json={"category": "目标分类"})

    response = client.post(
        "/api/documents/categories/rename",
        json={"old_name": "旧分类", "new_name": "目标分类"},
    )

    assert response.status_code == 200, response.text
    assert response.json()["updated_count"] == 2
    merged = client.get("/api/documents", params={"category": "目标分类"}).json()
    assert merged["total"] == 3

    missing = client.post(
        "/api/documents/categories/rename",
        json={"old_name": "不存在", "new_name": "目标分类"},
    )
    assert missing.json()["updated_count"] == 0


def test_list_documents_combines_all_filters(api) -> None:
    client, session, _, _ = api
    both = _upload(client, "both.pdf")
    ai_only = _upload(client, "ai-only.pdf")
    uncategorized = _upload(client, "loose.pdf")

    client.patch(
        f"/api/documents/{both}",
        json={"category": "课程讲义", "tags": ["AI", "ML"]},
    )
    client.patch(
        f"/api/documents/{ai_only}",
        json={"category": "学术论文", "tags": ["AI"]},
    )
    client.patch(f"/api/documents/{uncategorized}", json={"tags": ["ML"]})
    _set_summary(
        session,
        both,
        full_summary="## 关键结论\n本文讨论向量检索的召回评估。",
        insights=[{"text": "需要 golden set 做基线", "page": 2}],
    )

    multi_tag = client.get(
        "/api/documents",
        params=[("tags", "AI"), ("tags", "ML")],
    ).json()
    assert [row["id"] for row in multi_tag["documents"]] == [both]

    unclassified = client.get(
        "/api/documents", params={"uncategorized": "true"}
    ).json()
    assert [row["id"] for row in unclassified["documents"]] == [uncategorized]

    summarized = client.get("/api/documents", params={"has_summary": "true"}).json()
    assert [row["id"] for row in summarized["documents"]] == [both]

    by_category = client.get(
        "/api/documents", params={"category": "学术论文"}
    ).json()
    assert [row["id"] for row in by_category["documents"]] == [ai_only]

    by_summary = client.get("/api/documents", params={"q": "向量检索"}).json()
    assert [row["id"] for row in by_summary["documents"]] == [both]

    by_insight = client.get("/api/documents", params={"q": "golden set"}).json()
    assert [row["id"] for row in by_insight["documents"]] == [both]

    by_tag = client.get("/api/documents", params={"q": "ml"}).json()
    assert {row["id"] for row in by_tag["documents"]} == {both, uncategorized}

    combined = client.get(
        "/api/documents",
        params={"category": "课程讲义", "has_summary": "true", "q": "向量"},
    ).json()
    assert [row["id"] for row in combined["documents"]] == [both]


def test_stats_include_summaries_categories_and_tags(api) -> None:
    client, session, _, _ = api
    first = _upload(client, "first.pdf")
    second = _upload(client, "second.pdf")
    _upload(client, "third.pdf")
    client.patch(f"/api/documents/{first}", json={"category": "课程讲义", "tags": ["AI"]})
    client.patch(f"/api/documents/{second}", json={"category": "课程讲义", "tags": ["AI", "ML"]})
    _set_summary(session, first, full_summary="第一份总结")

    stats = client.get("/api/documents/stats").json()

    assert stats["total"] == 3
    assert stats["summarized"] == 1
    assert stats["categories"] == [{"name": "课程讲义", "count": 2}]
    assert stats["tags"] == [
        {"name": "AI", "count": 2},
        {"name": "ML", "count": 1},
    ]


def test_document_response_exposes_summary_metadata(api) -> None:
    client, session, _, _ = api
    document_id = _upload(client)
    _set_summary(
        session,
        document_id,
        full_summary="## 标题\n\n第一行内容。\n第二行内容。",
        insights=[{"text": "洞察一", "page": 1}, {"text": "洞察二", "page": None}],
    )

    body = client.get(f"/api/documents/{document_id}").json()

    assert body["has_summary"] is True
    assert body["full_summary"].startswith("## 标题")
    assert body["summary_excerpt"] == "标题 第一行内容。 第二行内容。"
    assert len(body["summary_excerpt"]) <= 120
    assert body["key_insights"] == [
        {"text": "洞察一", "page": 1},
        {"text": "洞察二", "page": None},
    ]
    assert body["summary_updated_at"] is not None


def test_file_endpoint_streams_inline_with_nosniff(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)

    response = client.get(f"/api/documents/{document_id}/file")

    assert response.status_code == 200
    assert response.content == b"%PDF-1.7 fake body"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["content-disposition"].startswith("inline")


def test_file_endpoint_switches_to_attachment(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)

    response = client.get(
        f"/api/documents/{document_id}/file", params={"download": "1"}
    )

    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert "policy.pdf" in response.headers["content-disposition"]


def test_file_endpoint_supports_range_requests(api) -> None:
    client, _, _, _ = api
    document_id = _upload(client)

    response = client.get(
        f"/api/documents/{document_id}/file", headers={"Range": "bytes=0-3"}
    )

    assert response.status_code == 206
    assert response.content == b"%PDF"
    assert response.headers["content-range"].startswith("bytes 0-3/")


def test_file_endpoint_serves_processing_and_failed_documents(api) -> None:
    client, session, owner, upload_dir = api
    upload_dir.mkdir(parents=True, exist_ok=True)
    ids: list[str] = []
    for status in ("processing", "failed"):
        path = upload_dir / f"{status}.pdf"
        path.write_bytes(f"{status} bytes".encode())
        document = Document(
            owner_id=owner.id,
            original_filename=f"{status}.pdf",
            stored_filename=path.name,
            file_path=str(path),
            file_size_bytes=path.stat().st_size,
            status=status,
        )
        session.add(document)
        session.commit()
        session.refresh(document)
        ids.append(document.id)

    for document_id in ids:
        response = client.get(f"/api/documents/{document_id}/file")
        assert response.status_code == 200


def test_file_endpoint_answers_409_when_the_file_is_missing(api) -> None:
    client, _, _, upload_dir = api
    document_id = _upload(client)
    for path in upload_dir.iterdir():
        path.unlink()

    response = client.get(f"/api/documents/{document_id}/file")

    assert response.status_code == 409


def test_file_endpoint_hides_other_owners_documents(api) -> None:
    client, session, _, upload_dir = api
    upload_dir.mkdir(parents=True, exist_ok=True)
    other = User(email="other@example.com", password_hash="x", role="member")
    session.add(other)
    session.commit()
    session.refresh(other)
    path = upload_dir / "other.pdf"
    path.write_bytes(b"other owner bytes")
    document = Document(
        owner_id=other.id,
        original_filename="other.pdf",
        stored_filename=path.name,
        file_path=str(path),
        file_size_bytes=path.stat().st_size,
        status="ready",
    )
    session.add(document)
    session.commit()
    session.refresh(document)

    response = client.get(f"/api/documents/{document.id}/file")

    assert response.status_code == 404


def test_reindex_keeps_the_saved_summary(api) -> None:
    client, session, _, _ = api
    document_id = _upload(client)
    _set_summary(
        session,
        document_id,
        full_summary="保留的总结内容",
        insights=[{"text": "保留洞察", "page": 3}],
    )
    before = session.get(Document, document_id)
    assert before is not None
    saved_time = before.summary_updated_at
    assert saved_time is not None

    response = client.post(f"/api/documents/{document_id}/reindex")

    assert response.status_code == 202
    body = response.json()
    assert body["full_summary"] == "保留的总结内容"
    assert body["has_summary"] is True
    assert body["key_insights"] == [{"text": "保留洞察", "page": 3}]
    session.refresh(before)
    assert before.summary_updated_at is not None
    assert before.summary_updated_at.replace(tzinfo=None) == saved_time.replace(tzinfo=None)


def test_startup_adds_document_columns_and_migrates_summary(tmp_path: Path) -> None:
    database_path = tmp_path / "legacy.db"
    # ``with sqlite3.connect(...)`` commits the transaction but leaves the
    # handle open, which keeps the file locked on Windows. Close it explicitly
    # before the SQLAlchemy engine opens the same path.
    connection = sqlite3.connect(database_path)
    try:
        connection.executescript(
            """
            CREATE TABLE users (
                id VARCHAR(36) PRIMARY KEY,
                email VARCHAR(320) NOT NULL,
                password_hash VARCHAR(512) NOT NULL,
                role VARCHAR(16) NOT NULL,
                created_at DATETIME NOT NULL
            );
            CREATE TABLE documents (
                id VARCHAR(36) PRIMARY KEY,
                owner_id VARCHAR(36) NOT NULL,
                original_filename VARCHAR(512) NOT NULL,
                stored_filename VARCHAR(512) NOT NULL,
                file_path VARCHAR(1024) NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                chunk_count INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL,
                error_message TEXT,
                summary TEXT,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL
            );
            """
        )
        connection.execute(
            "INSERT INTO users VALUES (?, ?, ?, ?, ?)",
            ("owner", "owner@example.com", "hash", "member", "2026-01-01 00:00:00"),
        )
        connection.execute(
            "INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc-1",
                "owner",
                "policy.pdf",
                "stored.pdf",
                "/tmp/stored.pdf",
                10,
                1,
                1,
                "ready",
                None,
                "旧版总结",
                "2026-01-01 00:00:00",
                "2026-01-01 00:00:00",
            ),
        )
        connection.commit()
    finally:
        connection.close()

    database = Database(f"sqlite:///{database_path.as_posix()}")
    try:
        database.create_all()
        # Idempotent: a second startup must not fail or duplicate the backfill.
        database.create_all()
        with database.engine.connect() as connection:
            columns = {
                row[1] for row in connection.execute(text("PRAGMA table_info(documents)"))
            }
            row = connection.execute(
                text("SELECT full_summary, tags_json FROM documents WHERE id = 'doc-1'")
            ).one()
            indexes = {
                row[1] for row in connection.execute(text("PRAGMA index_list(documents)"))
            }
    finally:
        database.dispose()

    assert {
        "category",
        "tags_json",
        "full_summary",
        "key_insights_json",
        "summary_updated_at",
    } <= columns
    assert row[0] == "旧版总结"
    assert row[1] == "[]"
    assert "ix_documents_category" in indexes
