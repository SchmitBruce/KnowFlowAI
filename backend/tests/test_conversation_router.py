"""Conversation list, rename and delete endpoints (P3-04 backend)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import Database, get_db
from app.db.models import ChatMessage, Conversation, Document, User, utc_now
from app.main import app


def _user(session: Session, email: str) -> User:
    user = User(email=email, password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _conversation(
    session: Session,
    owner_id: str,
    title: str,
    *,
    minutes_ago: int = 0,
    document_id: str | None = None,
    messages: int = 0,
) -> Conversation:
    timestamp = utc_now() - timedelta(minutes=minutes_ago)
    conversation = Conversation(
        owner_id=owner_id,
        document_id=document_id,
        title=title,
        created_at=timestamp,
        updated_at=timestamp,
    )
    session.add(conversation)
    for index in range(messages):
        session.add(
            ChatMessage(
                conversation=conversation,
                role="user" if index % 2 == 0 else "assistant",
                content=f"message {index}",
                sources_json="[]",
                created_at=timestamp + timedelta(microseconds=index),
            )
        )
    session.commit()
    session.refresh(conversation)
    return conversation


@pytest.fixture
def conversation_api(tmp_path: Path) -> Iterator[tuple[TestClient, Session, User, User]]:
    database = Database(f"sqlite:///{(tmp_path / 'conversations.db').as_posix()}")
    database.create_all()
    session = database.session()
    owner = _user(session, "owner@example.com")
    other = _user(session, "other@example.com")

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: owner
    client = TestClient(app)
    try:
        yield client, session, owner, other
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def test_list_returns_only_owned_conversations_newest_first(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, other = conversation_api
    _conversation(session, owner.id, "older", minutes_ago=10)
    _conversation(session, owner.id, "newer", minutes_ago=1)
    _conversation(session, other.id, "someone else's", minutes_ago=0)

    response = client.get("/api/chat/")

    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["total"] == 2
    assert [item["title"] for item in payload["conversations"]] == ["newer", "older"]


def test_list_reports_message_count_and_document_name(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    document = Document(
        owner_id=owner.id,
        original_filename="policy.pdf",
        stored_filename="stored.pdf",
        file_path="policy.pdf",
        status="ready",
    )
    session.add(document)
    session.commit()
    _conversation(session, owner.id, "bound", document_id=document.id, messages=3)

    item = client.get("/api/chat/").json()["conversations"][0]

    assert item["document_name"] == "policy.pdf"
    assert item["message_count"] == 3
    assert item["document_id"] == document.id


def test_list_paginates(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    for index in range(3):
        _conversation(session, owner.id, f"thread-{index}", minutes_ago=index)

    page = client.get("/api/chat/", params={"limit": 1, "offset": 1}).json()

    assert page["total"] == 3
    assert [item["title"] for item in page["conversations"]] == ["thread-1"]


def test_rename_updates_the_title_and_updated_at(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    conversation = _conversation(session, owner.id, "old title", minutes_ago=30)
    previous_updated_at = conversation.updated_at

    response = client.patch(
        f"/api/chat/{conversation.id}",
        json={"title": "  Quarterly   retention review  "},
    )

    assert response.status_code == 200, response.text
    assert response.json()["title"] == "Quarterly retention review"
    session.expire_all()
    stored = session.get(Conversation, conversation.id)
    assert stored is not None
    assert stored.title == "Quarterly retention review"
    assert stored.updated_at > previous_updated_at


def test_rename_rejects_a_blank_title(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    conversation = _conversation(session, owner.id, "keep me")

    response = client.patch(f"/api/chat/{conversation.id}", json={"title": "   "})

    assert response.status_code == 422


def test_rename_rejects_a_title_over_sixty_characters(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    conversation = _conversation(session, owner.id, "keep me")

    response = client.patch(f"/api/chat/{conversation.id}", json={"title": "x" * 61})

    assert response.status_code == 422


def test_rename_and_delete_hide_another_users_conversation(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, _, other = conversation_api
    foreign = _conversation(session, other.id, "not mine")

    assert client.patch(f"/api/chat/{foreign.id}", json={"title": "hijack"}).status_code == 404
    assert client.delete(f"/api/chat/{foreign.id}").status_code == 404
    assert client.get(f"/api/chat/{foreign.id}").status_code == 404


def test_delete_removes_the_conversation_and_its_messages(
    conversation_api: tuple[TestClient, Session, User, User],
) -> None:
    client, session, owner, _ = conversation_api
    conversation = _conversation(session, owner.id, "doomed", messages=2)

    response = client.delete(f"/api/chat/{conversation.id}")

    assert response.status_code == 204
    assert response.content == b""
    session.expire_all()
    assert session.get(Conversation, conversation.id) is None
    remaining = session.scalar(
        select(func.count())
        .select_from(ChatMessage)
        .where(ChatMessage.conversation_id == conversation.id)
    )
    assert remaining == 0


def test_conversation_endpoints_require_auth(tmp_path: Path) -> None:
    database = Database(f"sqlite:///{(tmp_path / 'anonymous.db').as_posix()}")
    database.create_all()
    session = database.session()

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides.pop(get_current_user, None)
    client = TestClient(app)
    try:
        assert client.get("/api/chat/").status_code == 401
        assert client.patch("/api/chat/whatever", json={"title": "x"}).status_code == 401
        assert client.delete("/api/chat/whatever").status_code == 401
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()
