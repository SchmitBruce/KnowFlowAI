from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.database import Database
from app.db.models import ChatMessage, Conversation, Document, User
from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationService,
    make_conversation_title,
)

SOURCE = {
    "document_id": "doc-1",
    "document_name": "policy.pdf",
    "page": 2,
    "chunk_index": 3,
    "text_snippet": "Records are retained for seven years.",
}


def _database(tmp_path: Path) -> Database:
    database = Database(f"sqlite:///{(tmp_path / 'conversations.db').as_posix()}")
    database.create_all()
    return database


def _user(session: Session, email: str = "conversation@example.com") -> User:
    user = User(email=email, password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _document(session: Session, owner_id: str) -> Document:
    document = Document(
        owner_id=owner_id,
        original_filename="policy.pdf",
        stored_filename="stored.pdf",
        file_path="stored.pdf",
        status="ready",
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def test_title_normalizes_whitespace_and_is_truncated_to_60_characters() -> None:
    title = make_conversation_title("  Explain   the retention policy " + "x" * 80)

    assert title == ("Explain the retention policy " + "x" * 80)[:60]
    assert "  " not in title


def test_conversation_and_messages_survive_a_database_restart(tmp_path: Path) -> None:
    database = _database(tmp_path)
    session = database.session()
    user = _user(session)
    document = _document(session, user.id)
    service = ConversationService(session)
    conversation = service.create_conversation(
        owner_id=user.id,
        document_id=document.id,
        first_message="Explain the retention policy",
    )
    service.record_exchange(
        conversation,
        user_content="Explain the retention policy",
        assistant_content="Records are retained for seven years.",
        sources=[SOURCE],
    )
    conversation_id = conversation.id
    session.close()
    database.dispose()

    reopened = Database(f"sqlite:///{(tmp_path / 'conversations.db').as_posix()}")
    reopened.create_all()
    reopened_session = reopened.session()
    try:
        restored = ConversationService(reopened_session).get_conversation(
            conversation_id,
            owner_id=user.id,
        )

        assert restored.title == "Explain the retention policy"
        assert restored.document_id == document.id
        assert [(item.role, item.content) for item in restored.messages] == [
            ("user", "Explain the retention policy"),
            ("assistant", "Records are retained for seven years."),
        ]
        assert restored.messages[1].sources() == [SOURCE]
    finally:
        reopened_session.close()
        reopened.dispose()


def test_recent_history_returns_only_the_configured_tail(tmp_path: Path) -> None:
    database = _database(tmp_path)
    session = database.session()
    try:
        service = ConversationService(session)
        user = _user(session)
        conversation = service.create_conversation(
            owner_id=user.id,
            document_id=None,
            first_message="First question",
        )
        for index in range(4):
            service.record_exchange(
                conversation,
                user_content=f"User {index}",
                assistant_content=f"Assistant {index}",
                sources=[],
            )

        history = service.recent_history(conversation.id, owner_id=user.id, limit=3)

        assert history == [
            {"role": "assistant", "content": "Assistant 2"},
            {"role": "user", "content": "User 3"},
            {"role": "assistant", "content": "Assistant 3"},
        ]
        assert service.recent_history(conversation.id, owner_id=user.id, limit=6)[-2:] == [
            {"role": "user", "content": "User 3"},
            {"role": "assistant", "content": "Assistant 3"},
        ]
    finally:
        session.close()
        database.dispose()


def test_unknown_conversation_raises_a_domain_error(tmp_path: Path) -> None:
    database = _database(tmp_path)
    session = database.session()
    try:
        user = _user(session)
        with pytest.raises(ConversationNotFoundError):
            ConversationService(session).get_conversation("missing", owner_id=user.id)
    finally:
        session.close()
        database.dispose()


def test_deleting_a_document_cascades_to_conversations_and_messages(tmp_path: Path) -> None:
    database = _database(tmp_path)
    session = database.session()
    try:
        user = _user(session)
        document = _document(session, user.id)
        service = ConversationService(session)
        conversation = service.create_conversation(
            owner_id=user.id,
            document_id=document.id,
            first_message="What is the policy?",
        )
        service.record_exchange(
            conversation,
            user_content="What is the policy?",
            assistant_content="Follow the retention schedule.",
            sources=[],
        )

        session.delete(document)
        session.commit()

        assert session.scalar(select(func.count()).select_from(Conversation)) == 0
        assert session.scalar(select(func.count()).select_from(ChatMessage)) == 0
    finally:
        session.close()
        database.dispose()
