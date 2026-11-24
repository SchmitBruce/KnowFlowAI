"""Conversation and message persistence use cases."""

from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import ChatMessage, Conversation, utc_now

TITLE_MAX_LENGTH = 60


class ConversationNotFoundError(LookupError):
    """Raised when a conversation id does not exist."""

    def __init__(self, conversation_id: str) -> None:
        super().__init__(f"Conversation '{conversation_id}' was not found.")
        self.conversation_id = conversation_id


def make_conversation_title(message: str) -> str:
    """Build a compact title from the first user message."""
    normalized = " ".join(message.split())
    return normalized[:TITLE_MAX_LENGTH] or "Untitled conversation"


class ConversationService:
    """Create conversations and persist ordered chat exchanges."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def create_conversation(
        self,
        *,
        owner_id: str,
        document_id: str | None,
        first_message: str,
    ) -> Conversation:
        conversation = Conversation(
            owner_id=owner_id,
            document_id=document_id,
            title=make_conversation_title(first_message),
        )
        self.session.add(conversation)
        return conversation

    def get_conversation(self, conversation_id: str, *, owner_id: str) -> Conversation:
        statement = (
            select(Conversation)
            .options(selectinload(Conversation.messages))
            .where(
                Conversation.id == conversation_id,
                Conversation.owner_id == owner_id,
            )
        )
        conversation = self.session.scalar(statement)
        if conversation is None:
            raise ConversationNotFoundError(conversation_id)
        return conversation

    def list_conversations(
        self,
        *,
        owner_id: str,
        limit: int,
        offset: int,
    ) -> tuple[list[tuple[Conversation, int]], int]:
        """Return one page of owned conversations plus their message counts."""
        total = self.session.scalar(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.owner_id == owner_id)
        )
        statement = (
            select(Conversation, func.count(ChatMessage.id))
            .outerjoin(ChatMessage, ChatMessage.conversation_id == Conversation.id)
            .options(selectinload(Conversation.document))
            .where(Conversation.owner_id == owner_id)
            .group_by(Conversation.id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = self.session.execute(statement).all()
        return [(row[0], int(row[1])) for row in rows], int(total or 0)

    def rename_conversation(
        self,
        conversation_id: str,
        *,
        owner_id: str,
        title: str,
    ) -> Conversation:
        conversation = self.get_conversation(conversation_id, owner_id=owner_id)
        conversation.title = title
        conversation.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(conversation)
        return conversation

    def delete_conversation(self, conversation_id: str, *, owner_id: str) -> None:
        conversation = self.get_conversation(conversation_id, owner_id=owner_id)
        self.session.delete(conversation)
        self.session.commit()

    def recent_history(
        self,
        conversation_id: str,
        *,
        owner_id: str,
        limit: int,
    ) -> list[dict[str, str]]:
        self.get_conversation(conversation_id, owner_id=owner_id)
        statement = (
            select(ChatMessage)
            .where(ChatMessage.conversation_id == conversation_id)
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(limit)
        )
        messages = list(reversed(list(self.session.scalars(statement))))
        return [{"role": message.role, "content": message.content} for message in messages]

    def record_exchange(
        self,
        conversation: Conversation,
        *,
        user_content: str,
        assistant_content: str,
        sources: list[dict[str, Any]],
    ) -> ChatMessage:
        """Persist one question/answer pair and return the assistant message."""
        timestamp = utc_now()
        assistant_message = ChatMessage(
            conversation=conversation,
            role="assistant",
            content=assistant_content,
            sources_json=json.dumps(sources, ensure_ascii=False),
            created_at=timestamp + timedelta(microseconds=1),
        )
        self.session.add_all(
            [
                ChatMessage(
                    conversation=conversation,
                    role="user",
                    content=user_content,
                    sources_json="[]",
                    created_at=timestamp,
                ),
                assistant_message,
            ]
        )
        conversation.updated_at = timestamp
        self.session.commit()
        self.session.refresh(conversation)
        return assistant_message
