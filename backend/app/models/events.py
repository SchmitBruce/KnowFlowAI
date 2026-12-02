"""Pydantic payloads for the streaming protocol (chat P2-06, summary T5).

The chat protocol is defined in ``docs/adr/ADR-003-streaming-answer-protocol.md``;
the document summary stream reuses the same frame layout. Frames are rendered
here so the wire format can be asserted in unit tests without starting an ASGI
server.

Every frame is ``event: <name>`` followed by a single-line JSON ``data:``
payload and a blank line. Real newlines inside text are escaped by
``json.dumps``, so a payload can never break the framing.
"""

from __future__ import annotations

import json
from typing import ClassVar, Literal

from pydantic import BaseModel, Field

from app.models.schemas import KeyInsightItem, SourceChunk, SummaryCoverage

FinishReason = Literal["complete", "error", "cancelled"]
StreamErrorCode = Literal["generation_failed", "internal_error"]
SummaryFinishReason = Literal["complete", "error"]


class StreamEvent(BaseModel):
    """Base class that renders one server-sent event frame."""

    event: ClassVar[str]

    def to_sse(self) -> str:
        payload = json.dumps(
            self.model_dump(mode="json"),
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return f"event: {self.event}\ndata: {payload}\n\n"


class StreamStarted(StreamEvent):
    """First frame; the conversation already exists in the database."""

    event: ClassVar[str] = "start"

    conversation_id: str
    provider_model: str | None = None


class StreamSources(StreamEvent):
    """Citations for the answer that follows, sent before any token."""

    event: ClassVar[str] = "sources"

    sources: list[SourceChunk] = Field(default_factory=list)


class StreamToken(StreamEvent):
    """One text delta. Empty deltas are dropped by the producer."""

    event: ClassVar[str] = "token"

    text: str = Field(min_length=1)


class StreamError(StreamEvent):
    """A user-safe failure notice; always followed by ``StreamClosed``."""

    event: ClassVar[str] = "error"

    code: StreamErrorCode
    message: str


class StreamClosed(StreamEvent):
    """Terminal frame; ``close`` replaces an OpenAI-style ``[DONE]`` sentinel."""

    event: ClassVar[str] = "close"

    conversation_id: str
    message_id: str | None = None
    finish_reason: FinishReason = "complete"
    token_count: int = Field(default=0, ge=0)
    provider_model: str | None = None


# --- Document summary stream (T5) ---
# Same framing as the chat stream, but with summary-specific event names and
# payloads. A summary produces no persisted rows: the client decides what to
# save through the separate PUT endpoint.


class SummaryStreamStarted(StreamEvent):
    """First frame; carries this run's coverage and resolved model signature."""

    event: ClassVar[str] = "start"

    document_id: str
    coverage: SummaryCoverage
    offline_fallback: bool = False
    provider_model: str | None = None


class SummaryStreamToken(StreamEvent):
    """One summary text delta, never a piece of the trailing JSON block."""

    event: ClassVar[str] = "summary_token"

    text: str = Field(min_length=1)


class SummaryStreamInsights(StreamEvent):
    """The structured key insights emitted once, before ``close``."""

    event: ClassVar[str] = "insights"

    items: list[KeyInsightItem] = Field(default_factory=list)


class SummaryStreamError(StreamEvent):
    """A user-safe failure notice; always followed by a summary ``close``."""

    event: ClassVar[str] = "error"

    code: StreamErrorCode
    message: str


class SummaryStreamClosed(StreamEvent):
    """Terminal frame for a document summary stream."""

    event: ClassVar[str] = "close"

    document_id: str
    finish_reason: SummaryFinishReason = "complete"
