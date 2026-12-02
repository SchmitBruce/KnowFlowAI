from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import Database, get_db
from app.db.models import ChatMessage, Conversation, Document, User
from app.main import app
from app.models.schemas import SourceChunk
from app.routers import chat

CITED_SOURCE = SourceChunk(
    document_id="doc-1",
    document_name="policy.pdf",
    page=2,
    chunk_index=3,
    text_snippet="Records are retained for seven years.",
)


class FakeStreamRag:
    """Stand-in for RAGService that streams deterministic deltas."""

    def __init__(self) -> None:
        self.tokens = ["Retention ", "is seven ", "years [1]."]
        self.retrieve_error: Exception | None = None
        self.stream_error: Exception | None = None
        self.fail_after: int | None = None
        self.retrievals: list[tuple[str, str | None, str]] = []
        self.histories: list[list[dict[str, str]]] = []

    def retrieve(
        self,
        message: str,
        document_id: str | None = None,
        *,
        owner_id: str,
        document_page_count: int | None = None,
    ) -> tuple[list[Any], None]:
        self.retrievals.append((message, document_id, owner_id))
        if self.retrieve_error is not None:
            raise self.retrieve_error
        return [], None

    def build_sources(self, chunks: list[Any]) -> list[SourceChunk]:
        return [CITED_SOURCE]

    def provider_model_for(self, provider: str | None) -> str:
        return f"{provider}/test-model" if provider else "offline"

    def stream_answer(
        self,
        message: str,
        chunks: list[Any],
        history: list[dict[str, str]] | None = None,
        *,
        coverage: Any = None,
        provider: str | None = None,
        result: Any = None,
    ) -> Iterator[str]:
        self.histories.append(list(history or []))
        if result is not None:
            result.provider_model = self.provider_model_for(provider)
        if self.stream_error is not None:
            raise self.stream_error
        for index, token in enumerate(self.tokens):
            if self.fail_after is not None and index >= self.fail_after:
                raise RuntimeError("provider dropped the stream")
            yield token


def parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    """Parse an SSE body into (event name, JSON payload) pairs."""
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        lines = block.split("\n")
        assert len(lines) == 2, f"unexpected frame: {block!r}"
        assert lines[0].startswith("event: ") and lines[1].startswith("data: ")
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


def event_names(events: list[tuple[str, dict[str, Any]]]) -> list[str]:
    return [name for name, _ in events]


def token_text(events: list[tuple[str, dict[str, Any]]]) -> str:
    return "".join(payload["text"] for name, payload in events if name == "token")


def _user(session: Session, email: str = "stream@example.com") -> User:
    user = User(email=email, password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    session.commit()
    return user


def _document(session: Session, filename: str, owner_id: str) -> Document:
    document = Document(
        owner_id=owner_id,
        original_filename=filename,
        stored_filename=f"{filename}.stored",
        file_path=filename,
        status="ready",
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    session.commit()
    return document


@pytest.fixture
def stream_api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, FakeStreamRag, Session, Database]]:
    database = Database(f"sqlite:///{(tmp_path / 'stream.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = _user(session)
    fake_rag = FakeStreamRag()
    monkeypatch.setattr(chat, "rag_service", fake_rag)

    def override_get_db() -> Iterator[Session]:
        # A fresh session per request mirrors production; the stream generator
        # persists through the engine, not the request session.
        request_session = database.session()
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        yield client, fake_rag, session, database
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def test_stream_emits_the_documented_event_sequence(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, session, _ = stream_api
    owner = session.scalar(select(User))
    assert owner is not None
    session.commit()

    response = client.post(
        "/api/chat/stream",
        json={"message": "How long are records kept?"},
    )

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["x-accel-buffering"] == "no"
    assert response.headers["cache-control"] == "no-cache"

    events = parse_sse(response.text)
    assert event_names(events) == [
        "start",
        "sources",
        "token",
        "token",
        "token",
        "close",
    ]
    assert events[0][1]["conversation_id"] == events[-1][1]["conversation_id"]
    assert events[1][1]["sources"] == [CITED_SOURCE.model_dump(mode="json")]
    assert token_text(events) == "Retention is seven years [1]."
    assert events[-1][1]["finish_reason"] == "complete"
    assert events[-1][1]["token_count"] == 3
    assert events[-1][1]["message_id"]

    conversation_id = events[0][1]["conversation_id"]
    assert fake_rag.retrievals == [("How long are records kept?", None, owner.id)]

    stored = client.get(f"/api/chat/{conversation_id}")
    assert stored.status_code == 200
    payload = stored.json()
    assert [(item["role"], item["content"]) for item in payload["messages"]] == [
        ("user", "How long are records kept?"),
        ("assistant", "Retention is seven years [1]."),
    ]
    assert payload["messages"][1]["sources"] == [CITED_SOURCE.model_dump(mode="json")]
    assert payload["messages"][1]["id"] == events[-1][1]["message_id"]


def test_stream_reuses_an_existing_conversation_and_sends_history(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, _, _ = stream_api
    first = parse_sse(
        client.post("/api/chat/stream", json={"message": "First question"}).text
    )
    conversation_id = first[0][1]["conversation_id"]

    second = parse_sse(
        client.post(
            "/api/chat/stream",
            json={"message": "Second question", "conversation_id": conversation_id},
        ).text
    )

    assert second[0][1]["conversation_id"] == conversation_id
    assert event_names(second)[-1] == "close"
    assert fake_rag.histories[1] == [
        {"role": "user", "content": "First question"},
        {"role": "assistant", "content": "Retention is seven years [1]."},
        {"role": "user", "content": "Second question"},
    ]

    refreshed = client.get(f"/api/chat/{conversation_id}").json()
    assert len(refreshed["messages"]) == 4


def test_retrieval_failure_emits_error_then_close_and_leaves_no_conversation(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, session, _ = stream_api
    fake_rag.retrieve_error = RuntimeError("vector store offline")

    response = client.post("/api/chat/stream", json={"message": "Any answer?"})

    events = parse_sse(response.text)
    assert event_names(events) == ["start", "error", "close"]
    assert events[1][1]["code"] == "generation_failed"
    assert "vector store offline" not in response.text, "internals must not leak"
    assert events[-1][1]["finish_reason"] == "error"
    assert events[-1][1]["message_id"] is None
    assert session.scalar(select(func.count()).select_from(Conversation)) == 0


def test_mid_stream_failure_persists_the_partial_answer(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, session, _ = stream_api
    fake_rag.fail_after = 2

    response = client.post("/api/chat/stream", json={"message": "Explain retention"})

    events = parse_sse(response.text)
    assert event_names(events) == ["start", "sources", "token", "token", "error", "close"]
    assert token_text(events) == "Retention is seven "
    assert events[-2][1]["code"] == "generation_failed"
    assert events[-1][1]["finish_reason"] == "error"
    assert events[-1][1]["token_count"] == 2

    conversation_id = events[0][1]["conversation_id"]
    session.expire_all()
    stored = session.scalar(
        select(ChatMessage).where(
            ChatMessage.conversation_id == conversation_id,
            ChatMessage.role == "assistant",
        )
    )
    assert stored is not None
    assert stored.content == "Retention is seven "
    assert session.scalar(select(func.count()).select_from(Conversation)) == 1


def test_stream_rejects_requests_without_a_token(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{(tmp_path / 'anonymous.db').as_posix()}")
    database.create_all()

    def override_get_db() -> Iterator[Session]:
        request_session = database.session()
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db
    try:
        response = TestClient(app).post("/api/chat/stream", json={"message": "hello"})

        assert response.status_code == 401
        assert response.headers["www-authenticate"] == "Bearer"
    finally:
        app.dependency_overrides.clear()
        database.dispose()


def test_stream_rejects_a_document_owned_by_another_user(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, session, _ = stream_api
    other = _user(session, "other@example.com")
    foreign_document = _document(session, "foreign.pdf", other.id)

    response = client.post(
        "/api/chat/stream",
        json={"message": "Read this", "document_id": foreign_document.id},
    )

    assert response.status_code == 404
    assert fake_rag.retrievals == []
    assert session.scalar(select(func.count()).select_from(Conversation)) == 0


def test_stream_routes_the_owner_id_into_retrieval(
    stream_api: tuple[TestClient, FakeStreamRag, Session, Database],
) -> None:
    client, fake_rag, session, _ = stream_api
    owner = session.scalar(select(User))
    assert owner is not None
    document = _document(session, "policy.pdf", owner.id)

    client.post(
        "/api/chat/stream",
        json={"message": "Retention?", "document_id": document.id},
    )

    assert fake_rag.retrievals == [("Retention?", document.id, owner.id)]
