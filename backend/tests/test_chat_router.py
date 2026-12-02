from __future__ import annotations

import asyncio
from collections.abc import Iterator
from pathlib import Path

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


class FakeRagService:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.histories: list[list[dict[str, str]]] = []
        self.document_ids: list[str | None] = []
        self.owner_ids: list[str] = []
        self.in_event_loop: list[bool] = []

    def query(
        self,
        message: str,
        history: list[dict[str, str]],
        document_id: str | None,
        *,
        owner_id: str,
        provider: str | None = None,
        result: object | None = None,
    ) -> tuple[str, list[SourceChunk]]:
        self.histories.append(history)
        self.document_ids.append(document_id)
        self.owner_ids.append(owner_id)
        if result is not None:
            result.provider_model = "offline"  # type: ignore[attr-defined]
        try:
            asyncio.get_running_loop()
        except RuntimeError:
            self.in_event_loop.append(False)
        else:
            # Running inline on the event loop blocks every other request.
            self.in_event_loop.append(True)
        if self.error is not None:
            raise self.error
        return f"Answer to: {message}", [CITED_SOURCE]


def _database(url: str) -> Database:
    database = Database(url)
    database.create_all()
    return database


def _client_for(session: Session, user: User) -> TestClient:
    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


def _user(session: Session, email: str = "chat@example.com") -> User:
    user = User(email=email, password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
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
    return document


@pytest.fixture
def chat_api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, FakeRagService, Session, Database]]:
    database = _database(f"sqlite:///{(tmp_path / 'chat.db').as_posix()}")
    session = database.session()
    user = _user(session)
    fake_rag = FakeRagService()
    monkeypatch.setattr(chat, "rag_service", fake_rag)
    client = _client_for(session, user)
    try:
        yield client, fake_rag, session, database
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def test_first_message_creates_a_persistent_titled_conversation(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    client, fake_rag, session, _ = chat_api
    message = "  Explain   the retention policy " + "x" * 80

    response = client.post("/api/chat/", json={"message": message})

    assert response.status_code == 200, response.text
    assert fake_rag.owner_ids == [session.scalar(select(User)).id]
    assert response.json()["sources"] == [CITED_SOURCE.model_dump()]
    conversation_id = response.json()["conversation_id"]
    assert fake_rag.histories == [[{"role": "user", "content": message}]]

    stored = client.get(f"/api/chat/{conversation_id}")
    assert stored.status_code == 200
    payload = stored.json()
    assert payload["title"] == ("Explain the retention policy " + "x" * 80)[:60]
    assert [(item["role"], item["content"]) for item in payload["messages"]] == [
        ("user", message),
        ("assistant", f"Answer to: {message}"),
    ]
    assert payload["messages"][1]["sources"] == [CITED_SOURCE.model_dump()]

    legacy = client.get(f"/api/chat/conversation/{conversation_id}")
    assert legacy.status_code == 200
    assert legacy.json()["messages"] == payload["messages"]


def test_conversation_history_survives_a_database_restart(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = f"sqlite:///{(tmp_path / 'restart.db').as_posix()}"
    database = _database(url)
    session = database.session()
    user = _user(session)
    fake_rag = FakeRagService()
    monkeypatch.setattr(chat, "rag_service", fake_rag)
    client = _client_for(session, user)
    try:
        response = client.post("/api/chat/", json={"message": "Remember this answer"})
        assert response.status_code == 200
        conversation_id = response.json()["conversation_id"]
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()

    reopened = _database(url)
    reopened_session = reopened.session()
    restored_user = reopened_session.get(User, user.id)
    assert restored_user is not None, "user must survive the restart"
    reopened_client = _client_for(reopened_session, restored_user)
    try:
        restored = reopened_client.get(f"/api/chat/{conversation_id}")

        assert restored.status_code == 200
        assert [item["content"] for item in restored.json()["messages"]] == [
            "Remember this answer",
            "Answer to: Remember this answer",
        ]
    finally:
        app.dependency_overrides.clear()
        reopened_session.close()
        reopened.dispose()


def test_chat_rejects_requests_without_a_token(tmp_path: Path) -> None:
    """The router must not fall back to an anonymous user when auth is missing."""
    database = _database(f"sqlite:///{(tmp_path / 'anonymous.db').as_posix()}")
    session = database.session()

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db
    try:
        client = TestClient(app)
        post = client.post("/api/chat/", json={"message": "hello"})
        get = client.get("/api/chat/anything")

        assert post.status_code == 401
        assert get.status_code == 401
        assert post.headers["www-authenticate"] == "Bearer"
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def test_legacy_string_sources_still_render(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    """Rows written before P2-04 stored plain strings; they must not 500."""
    client, _, session, _ = chat_api
    owner = session.scalar(select(User))
    assert owner is not None
    conversation = Conversation(owner_id=owner.id, title="Legacy")
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    session.add(
        ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            content="Legacy answer",
            sources_json='["Document"]',
        )
    )
    session.commit()

    response = client.get(f"/api/chat/{conversation.id}")

    assert response.status_code == 200, response.text
    assert response.json()["messages"][0]["sources"] == [
        {
            "document_id": "",
            "document_name": "Document",
            "page": None,
            "chunk_index": None,
            "text_snippet": "",
        }
    ]


def test_malformed_stored_sources_are_skipped(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    """A half-written citation row must not break reading the conversation."""
    client, _, session, _ = chat_api
    owner = session.scalar(select(User))
    assert owner is not None
    conversation = Conversation(owner_id=owner.id, title="Broken")
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    session.add(
        ChatMessage(
            conversation_id=conversation.id,
            role="assistant",
            content="Answer with a broken citation",
            sources_json='[{"document_id": "doc-1"}]',
        )
    )
    session.commit()

    response = client.get(f"/api/chat/{conversation.id}")

    assert response.status_code == 200, response.text
    assert response.json()["messages"][0]["sources"] == []


def test_unknown_conversation_returns_404(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    client, _, _, _ = chat_api

    assert client.get("/api/chat/missing").status_code == 404
    assert client.get("/api/chat/conversation/missing").status_code == 404


def test_conversation_cannot_switch_documents(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    client, fake_rag, session, _ = chat_api
    owner = session.scalar(select(User))
    assert owner is not None
    first_document = _document(session, "first.pdf", owner.id)
    second_document = _document(session, "second.pdf", owner.id)
    first = client.post(
        "/api/chat/",
        json={"message": "First document question", "document_id": first_document.id},
    )
    conversation_id = first.json()["conversation_id"]

    response = client.post(
        "/api/chat/",
        json={
            "message": "Second document question",
            "conversation_id": conversation_id,
            "document_id": second_document.id,
        },
    )

    assert response.status_code == 409
    assert len(fake_rag.histories) == 1


def test_rag_failure_rolls_back_a_new_conversation(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    client, fake_rag, session, _ = chat_api
    fake_rag.error = RuntimeError("provider unavailable")

    response = client.post("/api/chat/", json={"message": "Do not persist me"})

    assert response.status_code == 500
    assert session.scalar(select(func.count()).select_from(Conversation)) == 0


def test_batch_chat_runs_retrieval_outside_the_event_loop(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    """KF-006: a blocking RAG call must not stall the event loop."""
    client, fake_rag, _, _ = chat_api

    response = client.post("/api/chat/", json={"message": "Hello"})

    assert response.status_code == 200
    assert fake_rag.in_event_loop == [False]
