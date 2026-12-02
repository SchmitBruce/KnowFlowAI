"""ORM models for the document registry.

Schema decisions live in ``docs/adr/ADR-004-document-conversation-data-model.md``.
There is no jobs table: ADR-005 makes the ``documents`` row itself the record of
an index job, so ``status`` is the only queue state the system stores.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.database import Base

# Markdown syntax characters stripped from the summary excerpt. The excerpt is
# a one-line preview for list rows, not a rendering surface.
_MARKDOWN_MARKERS = re.compile(r"[#>*_`~\-\[\]()!|]")
SUMMARY_EXCERPT_LENGTH = 120


def parse_tags_json(raw: str | None) -> list[str]:
    """Decode ``tags_json`` tolerating legacy rows and malformed values."""
    if not raw:
        return []
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(decoded, list):
        return []
    return [item for item in decoded if isinstance(item, str)]


def parse_insights_json(raw: str | None) -> list[dict[str, Any]]:
    """Decode ``key_insights_json`` into ``{"text", "page"}`` objects."""
    if not raw:
        return []
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        return []
    if not isinstance(decoded, list):
        return []
    insights: list[dict[str, Any]] = []
    for item in decoded:
        if not isinstance(item, dict):
            continue
        text = item.get("text")
        if not isinstance(text, str) or not text.strip():
            continue
        page = item.get("page")
        insights.append({"text": text, "page": page if isinstance(page, int) else None})
    return insights


def build_summary_excerpt(full_summary: str | None) -> str | None:
    """Collapse a saved summary into a 120-character, marker-free excerpt."""
    if not full_summary:
        return None
    text = _MARKDOWN_MARKERS.sub(" ", full_summary)
    text = " ".join(text.split())
    if not text:
        return None
    return text[:SUMMARY_EXCERPT_LENGTH]


DocumentStatus = Literal["processing", "ready", "failed"]
ChatRole = Literal["user", "assistant"]
UserRole = Literal["member", "admin"]


def generate_uuid() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(UTC)


class User(Base):
    """A local account that owns documents and conversations."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)
    role: Mapped[UserRole] = mapped_column(String(16), default="member", nullable=False)
    # Bumped when a password changes so every previously issued JWT is rejected.
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    # Global default LLM preference; empty means "use the configured order".
    preferred_llm_provider: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    documents: Mapped[list[Document]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="owner",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Document(Base):
    """One uploaded document and its indexing state."""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    stored_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    file_size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    page_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(16), default="processing", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # T2 knowledge-base metadata: one optional category plus a JSON tag array.
    category: Mapped[str | None] = mapped_column(String(24), nullable=True, index=True)
    tags_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    # Persisted document summary (T5 writes these; T2 only exposes them).
    full_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    key_insights_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    summary_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    conversations: Mapped[list[Conversation]] = relationship(
        back_populates="document",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    owner: Mapped[User] = relationship(back_populates="documents")

    def to_dict(self) -> dict[str, object]:
        return {
            "id": self.id,
            "filename": self.original_filename,
            "file_type": Path(self.original_filename).suffix.lstrip(".").lower(),
            "status": self.status,
            "file_size_bytes": self.file_size_bytes,
            "page_count": self.page_count,
            "chunk_count": self.chunk_count,
            "error_message": self.error_message,
            "summary": self.summary,
            "category": self.category,
            "tags": parse_tags_json(self.tags_json),
            "has_summary": bool(self.full_summary and self.full_summary.strip()),
            "summary_excerpt": build_summary_excerpt(self.full_summary),
            "full_summary": self.full_summary,
            "key_insights": parse_insights_json(self.key_insights_json),
            "summary_updated_at": self.summary_updated_at,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }


class Conversation(Base):
    """A document-scoped chat thread."""

    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(60), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )
    owner: Mapped[User] = relationship(back_populates="conversations")
    document: Mapped[Document | None] = relationship(back_populates="conversations")
    messages: Mapped[list[ChatMessage]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="ChatMessage.created_at",
        passive_deletes=True,
    )


class Quiz(Base):
    """One generated quiz and the question snapshot shown to the user.

    ``questions_json`` stores every answer, explanation and citation so a
    completed attempt can still be reviewed after the source document is
    deleted (``document_id`` is ``ON DELETE SET NULL``). ``source_excerpt``
    only keeps the first 300 characters of custom text; custom quizzes are not
    added to the knowledge base.
    """

    __tablename__ = "quizzes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False)
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_label: Mapped[str] = mapped_column(String(256), nullable=False)
    source_excerpt: Mapped[str | None] = mapped_column(Text, nullable=True)
    difficulty: Mapped[str] = mapped_column(String(16), nullable=False)
    question_types_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    question_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    time_limit_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    questions_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    generated_by: Mapped[str] = mapped_column(String(16), nullable=False)
    provider_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    attempts: Mapped[list[QuizAttempt]] = relationship(
        back_populates="quiz",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="QuizAttempt.started_at",
    )


class QuizAttempt(Base):
    """One sitting of a quiz, including drafts and the final grading snapshot."""

    __tablename__ = "quiz_attempts"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    quiz_id: Mapped[str] = mapped_column(
        ForeignKey("quizzes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    owner_id: Mapped[str] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(16), default="in_progress", nullable=False)
    submitted_reason: Mapped[str | None] = mapped_column(String(16), nullable=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # While in progress this holds the latest ``active_seconds`` draft.
    duration_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    current_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    visited_indices_json: Mapped[str] = mapped_column(
        Text, default="[0]", nullable=False
    )
    answers_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    grading_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    score_percent: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correct_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    partial_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    wrong_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    quiz: Mapped[Quiz] = relationship(back_populates="attempts")


class ChatMessage(Base):
    """One user or assistant message in a conversation."""

    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role: Mapped[ChatRole] = mapped_column(String(16), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    sources_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    # Which model produced this reply: "{provider}/{model_name}" or "offline".
    # NULL for user messages and rows written before T4.
    provider_model: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )
    conversation: Mapped[Conversation] = relationship(back_populates="messages")

    def sources(self) -> list[dict[str, Any]]:
        """Return structured citations, tolerating rows written before P2-04.

        Rows persisted earlier hold plain strings. They are mapped to a
        citation-shaped object with an empty ``document_id`` so old
        conversations still render their source label instead of losing it.
        """
        try:
            decoded = json.loads(self.sources_json)
        except (TypeError, ValueError):
            return []
        if not isinstance(decoded, list):
            return []

        sources: list[dict[str, Any]] = []
        for item in decoded:
            if isinstance(item, dict):
                sources.append(item)
            elif isinstance(item, str):
                sources.append(
                    {
                        "document_id": "",
                        "document_name": item,
                        "page": None,
                        "chunk_index": None,
                        "text_snippet": "",
                    }
                )
        return sources
