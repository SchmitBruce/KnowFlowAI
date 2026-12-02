from __future__ import annotations

import json

import pytest
from pydantic import ValidationError

from app.models.events import (
    StreamClosed,
    StreamError,
    StreamSources,
    StreamStarted,
    StreamToken,
)
from app.models.schemas import SourceChunk

SOURCE = SourceChunk(
    document_id="doc-1",
    document_name="policy.pdf",
    page=2,
    chunk_index=3,
    text_snippet="Records are retained for seven years.",
)


def split_frame(frame: str) -> tuple[str, dict]:
    """Split one SSE frame exactly the way a browser parser would."""
    assert frame.endswith("\n\n"), "every frame ends with a blank line"
    body = frame[:-2]
    lines = body.split("\n")
    assert len(lines) == 2, f"unexpected frame layout: {frame!r}"
    assert lines[0].startswith("event: ")
    assert lines[1].startswith("data: ")
    return lines[0][len("event: ") :], json.loads(lines[1][len("data: ") :])


def test_start_frame_matches_the_documented_wire_format() -> None:
    frame = StreamStarted(conversation_id="conv-1").to_sse()

    assert frame == (
        'event: start\ndata: {"conversation_id":"conv-1","provider_model":null}\n\n'
    )
    assert split_frame(frame) == (
        "start",
        {"conversation_id": "conv-1", "provider_model": None},
    )


def test_token_text_cannot_break_the_frame() -> None:
    """A newline inside a delta must stay inside the JSON string."""
    frame = StreamToken(text="line one\nline two").to_sse()

    assert frame.count("\n") == 3, "two header lines plus the blank terminator"
    assert split_frame(frame) == ("token", {"text": "line one\nline two"})


def test_empty_tokens_are_rejected() -> None:
    with pytest.raises(ValidationError):
        StreamToken(text="")


def test_sources_frame_keeps_structured_citations() -> None:
    frame = StreamSources(sources=[SOURCE]).to_sse()
    name, payload = split_frame(frame)

    assert name == "sources"
    assert payload == {"sources": [SOURCE.model_dump(mode="json")]}
    assert payload["sources"][0]["page"] == 2


def test_sources_frame_defaults_to_an_empty_list() -> None:
    name, payload = split_frame(StreamSources().to_sse())

    assert name == "sources"
    assert payload == {"sources": []}


def test_error_frame_only_accepts_documented_codes() -> None:
    name, payload = split_frame(
        StreamError(code="internal_error", message="Please retry.").to_sse()
    )

    assert name == "error"
    assert payload == {"code": "internal_error", "message": "Please retry."}

    with pytest.raises(ValidationError):
        StreamError(code="provider exploded", message="x")  # type: ignore[arg-type]


def test_close_frame_carries_the_finish_reason() -> None:
    name, payload = split_frame(
        StreamClosed(
            conversation_id="conv-1",
            message_id="msg-9",
            finish_reason="complete",
            token_count=12,
            provider_model="deepseek/deepseek-chat",
        ).to_sse()
    )

    assert name == "close"
    assert payload == {
        "conversation_id": "conv-1",
        "message_id": "msg-9",
        "finish_reason": "complete",
        "token_count": 12,
        "provider_model": "deepseek/deepseek-chat",
    }


def test_close_frame_defaults_for_a_stream_that_produced_nothing() -> None:
    name, payload = split_frame(StreamClosed(conversation_id="conv-1").to_sse())

    assert name == "close"
    assert payload["message_id"] is None
    assert payload["finish_reason"] == "complete"
    assert payload["token_count"] == 0
    assert payload["provider_model"] is None
