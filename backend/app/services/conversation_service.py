"""Conversation and message persistence use cases."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.db.models import ChatMessage, ChatRole, Conversation, Document, utc_now

TITLE_MAX_LENGTH = 60
# Matched-message preview around the hit. Long enough to judge relevance,
# short enough for a sidebar row.
MATCHED_SNIPPET_CHARS = 80
MATCHED_SNIPPET_LEAD = 30


def _like_pattern(query: str) -> str:
    """Escape user text so ``%`` and ``_`` match literally."""
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def build_matched_snippet(
    content: str, query: str, *, limit: int = MATCHED_SNIPPET_CHARS
) -> str | None:
    """Return a plain-text window around the first case-insensitive hit."""
    text = " ".join(content.split())
    if not text:
        return None
    normalized_query = " ".join(query.split())
    index = text.casefold().find(normalized_query.casefold())
    if index < 0:
        return text[:limit]
    start = max(0, index - MATCHED_SNIPPET_LEAD)
    end = min(len(text), start + limit)
    if end < index + len(normalized_query):
        end = min(len(text), index + len(normalized_query))
    snippet = text[start:end]
    if start > 0:
        snippet = f"…{snippet}"
    if end < len(text):
        snippet = f"{snippet}…"
    return snippet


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
        query: str | None = None,
    ) -> tuple[list[tuple[Conversation, int, str | None]], int]:
        """Return one page of owned conversations plus their message counts.

        ``query`` matches the title, the linked document filename, or any
        message body, case-insensitively. ``matched_snippet`` is only filled
        when the hit is in a message body and the title itself did not match,
        so the sidebar can explain why an otherwise unrelated thread appeared.
        """
        normalized_query = " ".join(query.split()) if query else ""
        conditions: list[ColumnElement[bool]] = [Conversation.owner_id == owner_id]

        if normalized_query:
            pattern = _like_pattern(normalized_query)
            message_match = (
                select(ChatMessage.id)
                .where(
                    ChatMessage.conversation_id == Conversation.id,
                    ChatMessage.content.ilike(pattern, escape="\\"),
                )
                # ChatMessage is also outer-joined for the count, so pin the
                # correlation to Conversation or SQLAlchemy drops it entirely.
                .correlate(Conversation)
                .exists()
            )
            conditions.append(
                or_(
                    Conversation.title.ilike(pattern, escape="\\"),
                    Document.original_filename.ilike(pattern, escape="\\"),
                    message_match,
                )
            )

        count_statement = (
            select(func.count(func.distinct(Conversation.id)))
            .select_from(Conversation)
            .outerjoin(Document, Conversation.document_id == Document.id)
            .where(*conditions)
        )
        total = self.session.scalar(count_statement)

        statement = (
            select(Conversation, func.count(func.distinct(ChatMessage.id)))
            .outerjoin(ChatMessage, ChatMessage.conversation_id == Conversation.id)
            .outerjoin(Document, Conversation.document_id == Document.id)
            .options(selectinload(Conversation.document))
            .where(*conditions)
            .group_by(Conversation.id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(limit)
            .offset(offset)
        )
        rows = self.session.execute(statement).all()

        results: list[tuple[Conversation, int, str | None]] = []
        for conversation, message_count in rows:
            snippet = None
            title_matches = normalized_query.casefold() in conversation.title.casefold()
            if normalized_query and not title_matches:
                snippet = self._matched_snippet(conversation.id, normalized_query)
            results.append((conversation, int(message_count), snippet))
        return results, int(total or 0)

    def _matched_snippet(self, conversation_id: str, query: str) -> str | None:
        statement = (
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conversation_id,
                ChatMessage.content.ilike(_like_pattern(query), escape="\\"),
            )
            .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
            .limit(1)
        )
        message = self.session.scalar(statement)
        if message is None:
            return None
        return build_matched_snippet(message.content, query)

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

    def add_message(
        self,
        conversation: Conversation,
        *,
        role: ChatRole,
        content: str,
        sources: list[dict[str, Any]] | None = None,
        provider_model: str | None = None,
        created_at: datetime | None = None,
    ) -> ChatMessage:
        """Queue one message for persistence and return it."""
        message = ChatMessage(
            conversation=conversation,
            role=role,
            content=content,
            sources_json=json.dumps(sources or [], ensure_ascii=False),
            provider_model=provider_model,
            created_at=created_at or utc_now(),
        )
        self.session.add(message)
        return message

    def record_exchange(
        self,
        conversation: Conversation,
        *,
        user_content: str,
        assistant_content: str,
        sources: list[dict[str, Any]],
        provider_model: str | None = None,
    ) -> ChatMessage:
        """Persist one question/answer pair and return the assistant message."""
        timestamp = utc_now()
        self.add_message(
            conversation,
            role="user",
            content=user_content,
            created_at=timestamp,
        )
        assistant_message = self.add_message(
            conversation,
            role="assistant",
            content=assistant_content,
            sources=sources,
            provider_model=provider_model,
            created_at=timestamp + timedelta(microseconds=1),
        )
        conversation.updated_at = timestamp
        self.session.commit()
        self.session.refresh(conversation)
        return assistant_message
