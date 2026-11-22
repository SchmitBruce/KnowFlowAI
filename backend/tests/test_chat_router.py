from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.database import Database, get_db
from app.db.models import Conversation, Document
from app.main import app
from app.routers import chat


class FakeRagService:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.histories: list[list[dict[str, str]]] = []
        self.document_ids: list[str | None] = []

    def query(
        self,
        message: str,
        history: list[dict[str, str]],
        document_id: str | None,
    ) -> tuple[str, list[str]]:
        self.histories.append(history)
        self.document_ids.append(document_id)
        if self.error is not None:
            raise self.error
        return f"Answer to: {message}", ["Document"]


def _database(url: str) -> Database:
    database = Database(url)
    database.create_all()
    return database


def _client_for(session: Session) -> TestClient:
    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    return TestClient(app)


def _document(session: Session, filename: str) -> Document:
    document = Document(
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
    fake_rag = FakeRagService()
    monkeypatch.setattr(chat, "rag_service", fake_rag)
    client = _client_for(session)
    try:
        yield client, fake_rag, session, database
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def test_first_message_creates_a_persistent_titled_conversation(
    chat_api: tuple[TestClient, FakeRagService, Session, Database],
) -> None:
    client, fake_rag, _, _ = chat_api
    message = "  Explain   the retention policy " + "x" * 80

    response = client.post("/api/chat/", json={"message": message})

    assert response.status_code == 200, response.text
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
    assert payload["messages"][1]["sources"] == ["Document"]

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
    fake_rag = FakeRagService()
    monkeypatch.setattr(chat, "rag_service", fake_rag)
    client = _client_for(session)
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
    reopened_client = _client_for(reopened_session)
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
    first_document = _document(session, "first.pdf")
    second_document = _document(session, "second.pdf")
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
