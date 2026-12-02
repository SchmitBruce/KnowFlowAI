"""T5 single-document summary streaming, save and delete endpoints.

The stream is asserted frame by frame (``start`` -> ``summary_token`` ->
``insights`` -> ``close``) rather than against an ASGI server, mirroring the
chat stream tests. LLM generation itself is covered by the unit tests for the
sentinel relay and insight salvaging; the endpoint tests run the deterministic
offline path so no provider key is required.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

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
from app.services.document_processor import RetrievedChunk
from app.services.rag_service import ProviderUnavailableError
from app.services.summary_service import (
    KEY_INSIGHTS_SENTINEL,
    SummaryService,
    _relay_until_sentinel,
)


class FakeChunkProcessor:
    """Returns prepared chunks and records the owner/document scope it saw."""

    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self._chunks = chunks
        self.reads: list[tuple[str, str]] = []

    def get_all_chunks(
        self, *, owner_id: str, document_id: str | None = None
    ) -> list[RetrievedChunk]:
        self.reads.append((owner_id, document_id or ""))
        return list(self._chunks)


class FakeRag:
    """Offline/configured provider model without touching a real SDK."""

    def __init__(self, available_provider: str | None = None) -> None:
        self.available_provider = available_provider
        self.stream_calls: list[str] = []

    def provider_model_for(self, provider: str | None) -> str:
        if provider is None:
            if self.available_provider is None:
                return "offline"
            return f"{self.available_provider}/test-model"
        if provider != self.available_provider:
            raise ProviderUnavailableError(provider)
        return f"{provider}/test-model"

    def stream_answer(self, *args: Any, **kwargs: Any) -> Iterator[str]:
        self.stream_calls.append(str(kwargs.get("provider")))
        raise AssertionError("the offline path must not call the model")


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        lines = block.split("\n")
        assert len(lines) == 2, f"unexpected frame: {block!r}"
        assert lines[0].startswith("event: ") and lines[1].startswith("data: ")
        events.append((lines[0][len("event: ") :], json.loads(lines[1][len("data: ") :])))
    return events


@pytest.fixture
def api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, User, Settings, pytest.MonkeyPatch]]:
    settings = Settings(_env_file=None, upload_dir=tmp_path / "uploads")
    database = Database(f"sqlite:///{(tmp_path / 'summary.db').as_posix()}")
    database.create_all()
    session = database.session()
    owner = User(email="owner@example.com", password_hash="not-used", role="member")
    session.add(owner)
    session.commit()
    session.refresh(owner)
    rate_limiter.reset()

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    try:
        yield client, session, owner, settings, monkeypatch
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _document(
    session: Session,
    owner: User,
    *,
    status: str = "ready",
    page_count: int = 3,
    filename: str = "policy.pdf",
) -> Document:
    document = Document(
        owner_id=owner.id,
        original_filename=filename,
        stored_filename=f"{filename}.stored",
        file_path=f"/tmp/{filename}",
        file_size_bytes=128,
        page_count=page_count,
        chunk_count=0,
        status=status,
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _chunk(index: int, page: int | None, text: str) -> RetrievedChunk:
    metadata: dict[str, Any] = {
        "document_id": "doc",
        "owner_id": "owner",
        "filename": "policy.pdf",
        "chunk_index": index,
    }
    if page is not None:
        metadata["page_number"] = page
    return RetrievedChunk(text=text, metadata=metadata)


def _install(
    monkeypatch: pytest.MonkeyPatch,
    settings: Settings,
    chunks: list[RetrievedChunk],
    *,
    available_provider: str | None = None,
) -> tuple[SummaryService, FakeChunkProcessor, FakeRag]:
    processor = FakeChunkProcessor(chunks)
    rag = FakeRag(available_provider)
    service = SummaryService(settings=settings, processor=processor, rag=rag)
    monkeypatch.setattr(documents, "summary_service", service)
    return service, processor, rag


def test_stream_rejects_a_document_that_is_not_ready(api) -> None:
    client, session, owner, settings, monkeypatch = api
    document = _document(session, owner, status="processing")
    _install(monkeypatch, settings, [])

    response = client.post(f"/api/documents/{document.id}/summary/stream", json={})

    assert response.status_code == 409
    assert "尚未完成索引" in response.json()["detail"]


def test_offline_stream_emits_frames_and_has_no_write_side_effects(api) -> None:
    client, session, owner, settings, monkeypatch = api
    document = _document(session, owner, page_count=3)
    chunks = [
        _chunk(0, 1, "第一页介绍项目背景。"),
        _chunk(1, 2, "第二页说明核心方法。"),
        _chunk(2, 3, "第三页给出结论。"),
    ]
    _service, processor, _rag = _install(monkeypatch, settings, chunks)

    # No body at all: ``provider`` is optional and defaults to the deployment's
    # configured order (offline here because the fake reports no model).
    response = client.post(f"/api/documents/{document.id}/summary/stream")

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["cache-control"] == "no-cache"
    assert processor.reads == [(owner.id, document.id)]

    events = parse_sse(response.text)
    names = [name for name, _ in events]
    assert names[0] == "start"
    assert names[-1] == "close"
    assert "summary_token" in names
    assert "insights" in names

    start = events[0][1]
    assert start["document_id"] == document.id
    assert start["coverage"]["complete"] is True
    assert start["coverage"]["total_chunks"] == 3
    assert start["offline_fallback"] is True
    assert start["provider_model"] == "offline"

    insights = next(payload for name, payload in events if name == "insights")["items"]
    assert 3 <= len(insights) <= 7
    assert all(item["text"] for item in insights)

    summary = "".join(
        payload["text"] for name, payload in events if name == "summary_token"
    )
    assert "第一页介绍项目背景" in summary
    assert events[-1][1] == {"document_id": document.id, "finish_reason": "complete"}

    session.expire_all()
    stored = session.get(Document, document.id)
    assert stored is not None
    assert stored.full_summary is None
    assert stored.key_insights_json is None
    assert stored.summary_updated_at is None


def test_over_limit_documents_are_sampled_and_reported_incomplete(api) -> None:
    client, session, owner, settings, monkeypatch = api
    document = _document(session, owner, page_count=60)
    chunks = [
        _chunk(index, index + 1, f"第 {index + 1} 页关键内容 {index}。")
        for index in range(60)
    ]
    service, _processor, _rag = _install(monkeypatch, settings, chunks)

    selection = service._select_chunks(chunks, page_count=60)
    assert len(selection.chunks) == settings.full_document_chunk_limit == 40
    assert selection.chunks[0] is chunks[0]
    assert selection.chunks[-1] is chunks[-1]
    assert selection.coverage.complete is False

    response = client.post(f"/api/documents/{document.id}/summary/stream", json={})

    events = parse_sse(response.text)
    start = events[0][1]
    assert start["coverage"]["complete"] is False
    assert start["coverage"]["total_chunks"] == 60
    assert start["coverage"]["included_chunks"] == 40

    summary = "".join(
        payload["text"] for name, payload in events if name == "summary_token"
    )
    assert "关键内容 0" in summary
    assert "关键内容 59" in summary


def test_stream_rejects_an_unconfigured_explicit_provider(api) -> None:
    client, session, owner, settings, monkeypatch = api
    document = _document(session, owner)
    _install(monkeypatch, settings, [_chunk(0, 1, "文档内容。")], available_provider=None)

    response = client.post(
        f"/api/documents/{document.id}/summary/stream",
        json={"provider": "openai"},
    )

    assert response.status_code == 409
    assert "未配置密钥" in response.json()["detail"]


def test_put_saves_summary_and_normalizes_fields(api) -> None:
    client, session, owner, _, _ = api
    document = _document(session, owner, page_count=5)

    response = client.put(
        f"/api/documents/{document.id}/summary",
        json={
            "full_summary": "  ## 全文总结\n核心内容。  ",
            "key_insights": [
                {"text": "  洞察一  ", "page": 2},
                {"text": "洞察二", "page": None},
            ],
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_summary"] == "## 全文总结\n核心内容。"
    assert body["key_insights"] == [
        {"text": "洞察一", "page": 2},
        {"text": "洞察二", "page": None},
    ]
    assert body["has_summary"] is True
    assert body["summary_updated_at"] is not None

    stored = client.get(f"/api/documents/{document.id}").json()
    assert stored["full_summary"] == body["full_summary"]
    assert stored["key_insights"] == body["key_insights"]


@pytest.mark.parametrize(
    "payload",
    [
        {"full_summary": "   "},
        {"full_summary": "x" * 20_001},
        {"full_summary": "ok", "key_insights": [{"text": f"i{index}"} for index in range(16)]},
        {"full_summary": "ok", "key_insights": [{"text": "   "}]},
        {"full_summary": "ok", "key_insights": [{"text": "x" * 501}]},
        {"full_summary": "ok", "key_insights": [{"text": "x", "page": 0}]},
        {"full_summary": "ok", "key_insights": [{"text": "x", "page": 6}]},
    ],
)
def test_put_rejects_invalid_payloads(api, payload: dict[str, Any]) -> None:
    client, session, owner, _, _ = api
    document = _document(session, owner, page_count=5)

    response = client.put(f"/api/documents/{document.id}/summary", json=payload)

    assert response.status_code == 422, response.text


def test_put_and_delete_are_owner_scoped(api) -> None:
    client, session, owner, _, _ = api
    document = _document(session, owner, page_count=5)
    intruder = User(email="intruder@example.com", password_hash="x", role="member")
    session.add(intruder)
    session.commit()
    session.refresh(intruder)

    app.dependency_overrides[get_current_user] = lambda: intruder
    try:
        put = client.put(
            f"/api/documents/{document.id}/summary",
            json={"full_summary": "越权保存", "key_insights": []},
        )
        delete = client.delete(f"/api/documents/{document.id}/summary")
    finally:
        app.dependency_overrides[get_current_user] = lambda: owner

    assert put.status_code == 404
    assert delete.status_code == 404


def test_delete_clears_the_saved_summary(api) -> None:
    client, session, owner, _, _ = api
    document = _document(session, owner, page_count=5)
    client.put(
        f"/api/documents/{document.id}/summary",
        json={
            "full_summary": "已保存的总结",
            "key_insights": [{"text": "洞察", "page": 1}],
        },
    )

    response = client.delete(f"/api/documents/{document.id}/summary")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["full_summary"] is None
    assert body["key_insights"] == []
    assert body["has_summary"] is False
    assert body["summary_updated_at"] is None
    stored = client.get(f"/api/documents/{document.id}").json()
    assert stored["full_summary"] is None


def test_sentinel_relay_never_leaks_the_json_block() -> None:
    pieces = list(
        _relay_until_sentinel(
            iter(
                [
                    "全文",
                    "总结内容。",
                    KEY_INSIGHTS_SENTINEL,
                    '{"insights":',
                    "[]}",
                ]
            )
        )
    )
    summary = "".join(text for is_insights, text in pieces if not is_insights)
    raw = "".join(text for is_insights, text in pieces if is_insights)

    assert summary == "全文总结内容。"
    assert KEY_INSIGHTS_SENTINEL not in summary
    assert raw == '{"insights":[]}'


def test_unparsable_insights_are_salvaged_from_the_summary() -> None:
    settings = Settings(_env_file=None)
    service = SummaryService(
        settings=settings,
        processor=FakeChunkProcessor([]),
        rag=FakeRag(),
    )
    chunks = [_chunk(index, index + 1, f"第 {index + 1} 页的完整句子内容。") for index in range(3)]

    insights = service._finalize_insights(
        "这不是 JSON",
        "第一句完整的总结内容。第二句同样重要。第三句给出结论。",
        chunks,
    )

    assert 3 <= len(insights) <= 7
    assert all(item.text for item in insights)
