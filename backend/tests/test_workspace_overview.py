"""HTTP contract tests for the T7 workspace overview endpoint (spec §4.2)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user
from app.db.database import Database, get_db
from app.db.models import Conversation, Document, Quiz, QuizAttempt, User
from app.main import app

BASE = datetime(2026, 12, 1, 9, 0, tzinfo=UTC)


@pytest.fixture
def workspace(
    tmp_path,
) -> Iterator[tuple[TestClient, Session, User, User]]:
    database = Database(f"sqlite:///{(tmp_path / 'workspace.db').as_posix()}")
    database.create_all()
    session = database.session()

    owner = User(id="user-1", email="owner@example.com", password_hash="x", role="member")
    other = User(id="user-2", email="other@example.com", password_hash="x", role="member")
    session.add_all([owner, other])
    session.commit()

    current = {"user": owner}

    def override_get_db() -> Iterator[Session]:
        yield session

    def override_get_current_user() -> User:
        return current["user"]

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_current_user
    client = TestClient(app)
    try:
        yield client, session, owner, other
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _add_document(
    session: Session,
    owner: User,
    *,
    name: str,
    status: str = "ready",
    summary: str | None = None,
    updated_at: datetime | None = None,
) -> Document:
    document = Document(
        owner_id=owner.id,
        original_filename=name,
        stored_filename=f"{name}.bin",
        file_path=f"/tmp/{name}",
        file_size_bytes=1024,
        page_count=1,
        chunk_count=1,
        status=status,
        full_summary=summary,
        updated_at=updated_at or BASE,
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _add_conversation(session: Session, owner: User, title: str) -> Conversation:
    conversation = Conversation(owner_id=owner.id, title=title)
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def _add_quiz(
    session: Session, owner: User, title: str, *, created_at: datetime = BASE
) -> Quiz:
    quiz = Quiz(
        owner_id=owner.id,
        title=title,
        source_type="custom_text",
        source_label="自定义文本",
        difficulty="medium",
        question_count=4,
        generated_by="fallback",
        created_at=created_at,
    )
    session.add(quiz)
    session.commit()
    session.refresh(quiz)
    return quiz


def _add_attempt(
    session: Session,
    owner: User,
    quiz: Quiz,
    *,
    status: str,
    completed_at: datetime | None = None,
    score: int | None = None,
    correct: int = 0,
    partial: int = 0,
    wrong: int = 0,
) -> QuizAttempt:
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        owner_id=owner.id,
        status=status,
        started_at=(completed_at or BASE) - timedelta(minutes=5),
        completed_at=completed_at,
        score_percent=score,
        correct_count=correct,
        partial_count=partial,
        wrong_count=wrong,
    )
    session.add(attempt)
    session.commit()
    session.refresh(attempt)
    return attempt


def test_empty_workspace_reports_zero_metrics_and_no_health(workspace) -> None:
    client, _, _, _ = workspace

    response = client.get("/api/workspace/overview")

    assert response.status_code == 200
    body = response.json()
    assert body["metrics"] == {
        "document_total": 0,
        "document_ready": 0,
        "conversation_total": 0,
        "summarized_total": 0,
        "completed_quiz_count": 0,
        "completed_attempt_count": 0,
    }
    assert body["health"] == {
        "total": 0,
        "ready": 0,
        "processing": 0,
        "failed": 0,
        "health_percent": None,
    }
    assert body["recent_documents"] == []
    assert body["review_attempts"] == []


def test_workspace_overview_is_scoped_to_the_current_user(workspace) -> None:
    client, session, owner, other = workspace
    _add_document(session, other, name="other.pdf", summary="他人的总结")
    _add_conversation(session, other, "他人的会话")
    other_quiz = _add_quiz(session, other, "他人的题卷")
    _add_attempt(
        session,
        other,
        other_quiz,
        status="completed",
        completed_at=BASE + timedelta(hours=1),
        score=25,
        wrong=3,
    )
    _add_document(session, owner, name="mine.pdf")

    body = client.get("/api/workspace/overview").json()

    assert body["metrics"]["document_total"] == 1
    assert body["metrics"]["conversation_total"] == 0
    assert body["metrics"]["summarized_total"] == 0
    assert body["metrics"]["completed_quiz_count"] == 0
    assert body["metrics"]["completed_attempt_count"] == 0
    assert [doc["filename"] for doc in body["recent_documents"]] == ["mine.pdf"]
    assert body["review_attempts"] == []

    app.dependency_overrides[get_current_user] = lambda: other
    other_body = client.get("/api/workspace/overview").json()

    assert other_body["metrics"]["document_total"] == 1
    assert other_body["metrics"]["conversation_total"] == 1
    assert other_body["metrics"]["summarized_total"] == 1
    assert other_body["metrics"]["completed_quiz_count"] == 1
    assert other_body["metrics"]["completed_attempt_count"] == 1
    assert [doc["filename"] for doc in other_body["recent_documents"]] == ["other.pdf"]
    assert [item["quiz_id"] for item in other_body["review_attempts"]] == [other_quiz.id]


def test_metrics_reuse_document_conversation_and_quiz_definitions(workspace) -> None:
    client, session, owner, _ = workspace
    _add_document(session, owner, name="ready-summary.pdf", summary="已保存的总结")
    _add_document(session, owner, name="ready-plain.pdf")
    _add_document(session, owner, name="processing.pdf", status="processing")
    _add_document(session, owner, name="failed.pdf", status="failed")
    _add_conversation(session, owner, "会话一")
    _add_conversation(session, owner, "会话二")

    quiz_one = _add_quiz(session, owner, "题卷一")
    _add_attempt(
        session,
        owner,
        quiz_one,
        status="completed",
        completed_at=BASE + timedelta(hours=1),
        score=75,
        correct=3,
        wrong=1,
    )
    quiz_two = _add_quiz(session, owner, "题卷二")
    _add_attempt(
        session,
        owner,
        quiz_two,
        status="completed",
        completed_at=BASE + timedelta(hours=2),
        score=100,
        correct=4,
    )
    _add_attempt(
        session,
        owner,
        quiz_two,
        status="completed",
        completed_at=BASE + timedelta(hours=3),
        score=75,
        correct=3,
        wrong=1,
    )
    unfinished = _add_quiz(session, owner, "未完成题卷")
    _add_attempt(session, owner, unfinished, status="in_progress")
    _add_attempt(session, owner, unfinished, status="abandoned")

    body = client.get("/api/workspace/overview").json()

    assert body["metrics"] == {
        "document_total": 4,
        "document_ready": 2,
        "conversation_total": 2,
        "summarized_total": 1,
        "completed_quiz_count": 2,
        "completed_attempt_count": 3,
    }
    assert body["health"] == {
        "total": 4,
        "ready": 2,
        "processing": 1,
        "failed": 1,
        "health_percent": 50,
    }


def test_recent_documents_are_the_five_most_recently_updated(workspace) -> None:
    client, session, owner, _ = workspace
    for index in range(6):
        _add_document(
            session,
            owner,
            name=f"doc-{index}.pdf",
            updated_at=BASE + timedelta(minutes=index),
        )

    body = client.get("/api/workspace/overview").json()

    filenames = [doc["filename"] for doc in body["recent_documents"]]
    assert filenames == [
        "doc-5.pdf",
        "doc-4.pdf",
        "doc-3.pdf",
        "doc-2.pdf",
        "doc-1.pdf",
    ]


def test_review_attempts_take_latest_per_quiz_and_drop_graduated(workspace) -> None:
    client, session, owner, _ = workspace

    graduated = _add_quiz(session, owner, "已毕业题卷")
    _add_attempt(
        session,
        owner,
        graduated,
        status="completed",
        completed_at=BASE + timedelta(hours=1),
        score=50,
        wrong=2,
    )
    _add_attempt(
        session,
        owner,
        graduated,
        status="completed",
        completed_at=BASE + timedelta(hours=7),
        score=100,
        correct=4,
    )

    dropped_by_limit = _add_quiz(session, owner, "最早错题卷")
    _add_attempt(
        session,
        owner,
        dropped_by_limit,
        status="completed",
        completed_at=BASE + timedelta(hours=2),
        score=50,
        wrong=2,
    )

    kept_last = _add_quiz(session, owner, "第三新错题卷")
    last_attempt = _add_attempt(
        session,
        owner,
        kept_last,
        status="completed",
        completed_at=BASE + timedelta(hours=3),
        score=50,
        partial=1,
        wrong=1,
    )
    # A newer in-progress retake must not replace the latest completed attempt.
    _add_attempt(session, owner, kept_last, status="in_progress")

    kept_middle = _add_quiz(session, owner, "第二新错题卷")
    middle_attempt = _add_attempt(
        session,
        owner,
        kept_middle,
        status="completed",
        completed_at=BASE + timedelta(hours=4),
        score=25,
        wrong=3,
    )

    kept_first = _add_quiz(session, owner, "最新错题卷")
    _add_attempt(
        session,
        owner,
        kept_first,
        status="completed",
        completed_at=BASE + timedelta(hours=4, minutes=30),
        score=100,
        correct=4,
    )
    first_attempt = _add_attempt(
        session,
        owner,
        kept_first,
        status="completed",
        completed_at=BASE + timedelta(hours=6),
        score=75,
        partial=1,
        wrong=1,
    )

    body = client.get("/api/workspace/overview").json()

    review = body["review_attempts"]
    assert [item["quiz_id"] for item in review] == [
        kept_first.id,
        kept_middle.id,
        kept_last.id,
    ]
    assert [item["attempt_id"] for item in review] == [
        first_attempt.id,
        middle_attempt.id,
        last_attempt.id,
    ]
    assert [item["mistake_count"] for item in review] == [2, 3, 2]
    assert [item["score_percent"] for item in review] == [75, 25, 50]
    assert all(item["quiz_id"] != graduated.id for item in review)
    assert all(item["quiz_id"] != dropped_by_limit.id for item in review)
