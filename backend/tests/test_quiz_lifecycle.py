"""End-to-end lifecycle tests for the T6 quiz feature.

The real router and ``QuizService`` run against a SQLite database; only the
chunk reader and the model client are stubbed. This covers what the router
fake cannot: grading math, the closed-book guarantee, single-active
enforcement, timeout settlement, document-deletion archiving, the three
sources, generation tolerance and the learning dashboard counters.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limiter
from app.db.database import Database
from app.db.models import Document, Quiz, QuizAttempt, User
from app.main import app
from app.routers import quiz as quiz_router
from app.services.document_processor import RetrievedChunk
from app.services.quiz_service import QUIZ_DOCUMENT_NOT_READY, QuizService
from app.services.rag_service import ProviderGenerationError, ProviderUnavailableError

OWNER_ID = "user-1"

CUSTOM_TEXT = (
    "数据留存期为七年，到期后系统自动删除归档副本。"
    "审计日志统一写入审计平台，默认保存三年。"
    "备份文件每天凌晨生成，并写入异地机房。"
    "访问记录需要保留六个月，供安全审查使用。"
    "权限变更必须双人复核，并记录变更原因。"
    "密钥轮换每九十天执行一次，旧密钥随即吊销。"
)

QUESTIONS_MULTI_TYPE = {
    "questions": [
        {
            "type": "single_choice",
            "question": "留存期是几年？",
            "options": ["七年", "三年", "十年", "三十天"],
            "answer_indices": [0],
            "explanation": "原文写明七年。",
            "source_index": 1,
        },
        {
            "type": "multiple_choice",
            "question": "哪些做法出现在原文？",
            "options": ["异地备份", "双人复核", "明文存储", "跳过高危审批"],
            "answer_indices": [0, 1],
            "explanation": "原文同时要求异地备份与双人复核。",
            "source_index": 1,
        },
        {
            "type": "true_false",
            "question": "判断正误：数据留存期为七年。",
            "options": ["正确", "错误"],
            "answer_indices": [0],
            "explanation": "原文写明七年。",
            "source_index": 1,
        },
    ]
}


def _chunk(
    text: str,
    *,
    document_id: str,
    filename: str,
    page: int | None = 1,
    chunk_index: int = 0,
) -> RetrievedChunk:
    metadata: dict[str, Any] = {
        "document_id": document_id,
        "owner_id": OWNER_ID,
        "filename": filename,
        "chunk_index": chunk_index,
    }
    if page is not None:
        metadata["page_number"] = page
    return RetrievedChunk(text=text, metadata=metadata)


class StubProcessor:
    """Returns prepared chunks per document and records the requested scopes."""

    def __init__(self) -> None:
        self.by_document: dict[str, list[RetrievedChunk]] = {}
        self.calls: list[str | None] = []

    def list_chunks(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        limit: int = 10,
    ) -> list[RetrievedChunk]:
        self.calls.append(document_id)
        if document_id is not None:
            return list(self.by_document.get(document_id, []))[:limit]
        collected: list[RetrievedChunk] = []
        for chunks in self.by_document.values():
            collected.extend(chunks)
        return collected[:limit]


@dataclass
class ScriptedRag:
    """Offline by default; ``configured``/``raw`` turn it into a chat model."""

    configured: bool = False
    raw: str | None = None
    fail: bool = False
    prompts: list[str] = field(default_factory=list)

    def provider_model_for(self, provider: str | None) -> str:
        if provider is not None:
            if not self.configured:
                raise ProviderUnavailableError(provider)
            return f"{provider}/test-model"
        return "deepseek/test-model" if self.configured else "offline"

    def complete(
        self,
        prompt: str,
        *,
        temperature: float | None = None,
        provider: str | None = None,
        result: Any | None = None,
    ) -> str | None:
        self.prompts.append(prompt)
        if self.fail:
            raise ProviderGenerationError(provider or "deepseek")
        if provider is not None and not self.configured:
            raise ProviderUnavailableError(provider)
        if result is not None:
            result.provider_model = self.provider_model_for(provider)
        return self.raw


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SimpleNamespace]:
    settings = Settings(
        _env_file=None,
        upload_dir=tmp_path / "uploads",
        quiz_rate_limit_per_minute=120,
    )
    monkeypatch.setattr(quiz_router, "get_settings", lambda: settings)

    database = Database(f"sqlite:///{(tmp_path / 'quiz.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = User(id=OWNER_ID, email="owner@example.com", password_hash="x", role="member")
    session.add(user)
    session.commit()

    processor = StubProcessor()
    rag = ScriptedRag()
    service = QuizService(session, settings=settings, processor=processor, rag=rag)

    rate_limiter.reset()
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[quiz_router.get_quiz_service] = lambda: service
    client = TestClient(app)
    try:
        yield SimpleNamespace(
            client=client,
            session=session,
            user=user,
            processor=processor,
            rag=rag,
            service=service,
        )
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()
        session.close()
        database.dispose()


def _add_document(
    env: SimpleNamespace,
    *,
    name: str = "handbook.pdf",
    status: str = "ready",
    texts: list[str] | None = None,
) -> Document:
    texts = texts or ["数据留存期为七年，到期后自动删除。"]
    document = Document(
        owner_id=env.user.id,
        original_filename=name,
        stored_filename=name,
        file_path=f"/tmp/{name}",
        file_size_bytes=1024,
        page_count=len(texts),
        chunk_count=len(texts),
        status=status,
    )
    env.session.add(document)
    env.session.commit()
    env.session.refresh(document)
    env.processor.by_document[document.id] = [
        _chunk(
            text,
            document_id=document.id,
            filename=name,
            page=index + 1,
            chunk_index=index,
        )
        for index, text in enumerate(texts)
    ]
    return document


def _question(
    question_type: str,
    options: list[str],
    answers: list[int],
    *,
    question: str = "题目",
    explanation: str = "解析",
) -> dict[str, Any]:
    return {
        "type": question_type,
        "question": question,
        "options": options,
        "answer_indices": answers,
        "explanation": explanation,
        "citation": None,
    }


def _insert_quiz(
    env: SimpleNamespace,
    questions: list[dict[str, Any]],
    *,
    difficulty: str = "medium",
    time_limit_seconds: int | None = None,
    source_type: str = "custom_text",
    document_id: str | None = None,
    title: str = "测试题卷",
) -> Quiz:
    quiz = Quiz(
        owner_id=env.user.id,
        title=title,
        source_type=source_type,
        document_id=document_id,
        source_label="测试来源",
        source_excerpt=None,
        difficulty=difficulty,
        question_types_json=json.dumps(
            sorted({item["type"] for item in questions}), ensure_ascii=False
        ),
        question_count=len(questions),
        time_limit_seconds=time_limit_seconds,
        questions_json=json.dumps(questions, ensure_ascii=False),
        generated_by="fallback",
        provider_model="offline",
    )
    env.session.add(quiz)
    env.session.commit()
    env.session.refresh(quiz)
    return quiz


def _start_attempt(env: SimpleNamespace, quiz_id: str) -> dict[str, Any]:
    response = env.client.post(f"/api/quiz/{quiz_id}/attempts")
    assert response.status_code == 200, response.text
    return response.json()


# ---------------------------------------------------------------------------
# Grading
# ---------------------------------------------------------------------------
def test_grades_every_question_type_with_partial_credit(env) -> None:
    questions = [
        _question("single_choice", ["甲", "乙", "丙", "丁"], [1]),
        _question("multiple_choice", ["甲", "乙", "丙", "丁"], [0, 2]),
        _question("multiple_choice", ["甲", "乙", "丙", "丁"], [0, 2, 3]),
        _question("multiple_choice", ["甲", "乙", "丙", "丁"], [1, 3]),
        _question("true_false", ["正确", "错误"], [0]),
        _question("true_false", ["正确", "错误"], [0]),
    ]
    quiz = _insert_quiz(env, questions)
    attempt = _start_attempt(env, quiz.id)

    response = env.client.post(
        f"/api/quiz/attempts/{attempt['id']}/submit",
        json={
            "reason": "manual",
            "active_seconds": 0,
            "answers": [[1], [0, 2], [0, 2], [0, 2], [0], []],
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["submitted_reason"] == "manual"
    assert body["score_percent"] == 58  # round((1 + 1 + 0.5 + 0 + 1 + 0) / 6 * 100)
    assert (body["correct_count"], body["partial_count"], body["wrong_count"]) == (3, 1, 2)
    assert body["duration_seconds"] == 0

    review = body["review_questions"]
    assert review is not None
    assert [item["verdict"] for item in review] == [
        "correct",
        "correct",
        "partial",
        "wrong",
        "correct",
        "wrong",
    ]
    assert [item["earned_points"] for item in review] == [1.0, 1.0, 0.5, 0.0, 1.0, 0.0]
    # A non-empty proper subset scores half; a blank answer is a plain miss.
    assert review[2]["user_indices"] == [0, 2]
    assert review[5]["user_indices"] == []


def test_percent_rounds_half_up_when_the_fraction_is_high(env) -> None:
    quiz = _insert_quiz(
        env,
        [
            _question("single_choice", ["甲", "乙", "丙", "丁"], [0]),
            _question("single_choice", ["甲", "乙", "丙", "丁"], [0]),
            _question("single_choice", ["甲", "乙", "丙", "丁"], [0]),
        ],
    )
    attempt = _start_attempt(env, quiz.id)

    response = env.client.post(
        f"/api/quiz/attempts/{attempt['id']}/submit",
        json={"answers": [[0], [0], [1]]},
    )

    assert response.status_code == 200, response.text
    # 2 / 3 => 66.67, rounded up to 67 (not truncated to 66).
    assert response.json()["score_percent"] == 67


def test_effective_duration_is_capped_at_300_seconds_per_question(env) -> None:
    quiz = _insert_quiz(env, [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])])
    attempt = _start_attempt(env, quiz.id)

    stale = env.session.get(QuizAttempt, attempt["id"])
    assert stale is not None
    stale.started_at = datetime.now(UTC) - timedelta(hours=2)
    env.session.commit()

    response = env.client.post(
        f"/api/quiz/attempts/{attempt['id']}/submit",
        json={"answers": [[0]], "active_seconds": 100_000},
    )

    assert response.status_code == 200, response.text
    assert response.json()["duration_seconds"] == 300

    # The dashboard accumulates the capped duration, not the raw input.
    stats = env.client.get("/api/quiz/stats").json()
    assert stats["total_duration_seconds"] == 300


# ---------------------------------------------------------------------------
# Closed-book guarantee
# ---------------------------------------------------------------------------
def test_in_progress_attempt_never_exposes_answers(env) -> None:
    quiz = _insert_quiz(
        env,
        [_question("single_choice", ["甲", "乙", "丙", "丁"], [2], explanation="秘密解析")],
    )
    attempt = _start_attempt(env, quiz.id)

    response = env.client.get(f"/api/quiz/attempts/{attempt['id']}")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "in_progress"
    assert body["review_questions"] is None
    assert set(body["questions"][0]) == {"question_type", "question", "options"}
    serialized = json.dumps(body, ensure_ascii=False)
    assert "answer_indices" not in serialized
    assert "citation" not in serialized
    assert "秘密解析" not in serialized


def test_abandoned_attempt_still_hides_answers(env) -> None:
    quiz = _insert_quiz(
        env,
        [_question("multiple_choice", ["甲", "乙", "丙", "丁"], [0, 3], explanation="秘密解析")],
    )
    attempt = _start_attempt(env, quiz.id)

    abandoned = env.client.post(f"/api/quiz/attempts/{attempt['id']}/abandon")
    assert abandoned.status_code == 200
    assert abandoned.json()["status"] == "abandoned"

    body = env.client.get(f"/api/quiz/attempts/{attempt['id']}").json()
    assert body["status"] == "abandoned"
    assert body["review_questions"] is None
    serialized = json.dumps(body, ensure_ascii=False)
    assert "answer_indices" not in serialized
    assert "citation" not in serialized
    assert "秘密解析" not in serialized


# ---------------------------------------------------------------------------
# Generation tolerance and provider behaviour
# ---------------------------------------------------------------------------
def test_llm_generation_keeps_valid_multi_type_questions(env) -> None:
    document = _add_document(env)
    env.rag.configured = True
    env.rag.raw = json.dumps(QUESTIONS_MULTI_TYPE, ensure_ascii=False)

    response = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "document",
            "document_id": document.id,
            "count": 3,
        },
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["generated_by"] == "llm"
    assert body["quiz"]["question_count"] == 3
    assert {item["question_type"] for item in body["questions"]} == {
        "single_choice",
        "multiple_choice",
        "true_false",
    }


def test_malformed_questions_are_dropped_not_fatal(env) -> None:
    document = _add_document(env)
    env.rag.configured = True
    env.rag.raw = json.dumps(
        {
            "questions": [
                {
                    "type": "single_choice",
                    "question": "缺选项",
                    "options": ["A"],
                    "answer_indices": [0],
                },
                _question("single_choice", ["甲", "乙", "丙", "丁"], [0]),
            ]
        },
        ensure_ascii=False,
    )

    response = env.client.post(
        "/api/quiz/generate",
        json={"source_type": "document", "document_id": document.id, "count": 2},
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["quiz"]["question_count"] == 1
    assert "实际 1 道题" in body["message"]


def test_explicit_provider_never_falls_back(env) -> None:
    document = _add_document(env)

    env.rag.configured = False
    unavailable = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "document",
            "document_id": document.id,
            "provider": "openai",
        },
    )
    assert unavailable.status_code == 409

    env.rag.configured = True
    env.rag.fail = True
    failed = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "document",
            "document_id": document.id,
            "provider": "deepseek",
        },
    )
    assert failed.status_code == 502
    assert list(env.session.scalars(select(Quiz))) == []


# ---------------------------------------------------------------------------
# Single active attempt
# ---------------------------------------------------------------------------
def test_only_one_attempt_can_be_active_and_abandon_replaces_it(env) -> None:
    quiz = _insert_quiz(env, [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])])
    first = _start_attempt(env, quiz.id)

    blocked = env.client.post("/api/quiz/generate", json={"custom_text": CUSTOM_TEXT})
    assert blocked.status_code == 409
    detail = blocked.json()["detail"]
    assert detail["active_attempt"]["id"] == first["id"]

    retake = env.client.post(
        "/api/quiz/generate",
        json={
            "custom_text": CUSTOM_TEXT,
            "question_types": ["single_choice"],
            "count": 1,
            "abandon_active": True,
        },
    )
    assert retake.status_code == 200, retake.text
    new_attempt = retake.json()["attempt"]["id"]
    assert new_attempt != first["id"]

    old = env.client.get(f"/api/quiz/attempts/{first['id']}").json()
    assert old["status"] == "abandoned"
    assert old["review_questions"] is None

    active = env.client.get("/api/quiz/attempts/active")
    assert active.status_code == 200
    assert active.json()["id"] == new_attempt


# ---------------------------------------------------------------------------
# Timeout settlement
# ---------------------------------------------------------------------------
def test_expired_attempt_settles_as_completed_timeout(env) -> None:
    quiz = _insert_quiz(
        env,
        [_question("true_false", ["正确", "错误"], [0])],
        time_limit_seconds=60,
    )
    attempt = _start_attempt(env, quiz.id)

    row = env.session.get(QuizAttempt, attempt["id"])
    assert row is not None
    row.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    env.session.commit()

    response = env.client.get(f"/api/quiz/attempts/{attempt['id']}")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["status"] == "completed"
    assert body["submitted_reason"] == "timeout"
    assert body["score_percent"] == 0
    assert body["wrong_count"] == 1
    assert body["review_questions"] is not None

    assert env.client.get("/api/quiz/attempts/active").json() is None


# ---------------------------------------------------------------------------
# Document deletion keeps the archive
# ---------------------------------------------------------------------------
def test_deleting_the_document_keeps_the_quiz_archive(env) -> None:
    document = _add_document(env, name="policy.pdf")
    quiz = _insert_quiz(
        env,
        [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])],
        source_type="document",
        document_id=document.id,
    )
    attempt = _start_attempt(env, quiz.id)
    submitted = env.client.post(
        f"/api/quiz/attempts/{attempt['id']}/submit",
        json={"answers": [[0]]},
    )
    assert submitted.status_code == 200, submitted.text

    env.session.delete(document)
    env.session.commit()
    env.session.expire_all()

    archived = env.session.get(Quiz, quiz.id)
    assert archived is not None
    assert archived.document_id is None

    listing = env.client.get("/api/quiz")
    assert listing.status_code == 200
    assert listing.json()["quizzes"][0]["document_id"] is None

    review = env.client.get(f"/api/quiz/attempts/{attempt['id']}").json()
    assert review["status"] == "completed"
    assert review["review_questions"][0]["verdict"] == "correct"


# ---------------------------------------------------------------------------
# Three sources
# ---------------------------------------------------------------------------
def test_three_sources_select_the_right_content(env) -> None:
    doc_a = _add_document(
        env,
        name="alpha.pdf",
        texts=["数据留存期为七年，到期后自动删除。"],
    )
    doc_b = _add_document(
        env,
        name="beta.pdf",
        texts=["审计日志统一写入审计平台，保存三年。"],
    )
    doc_c = _add_document(
        env,
        name="pending.pdf",
        status="processing",
        texts=["这份文档仍在索引中，不应参与出题。"],
    )
    document_count = len(list(env.session.scalars(select(Document))))

    knowledge = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "knowledge_base",
            "count": 2,
            "question_types": ["single_choice"],
        },
    )
    assert knowledge.status_code == 200, knowledge.text
    knowledge_body = knowledge.json()
    assert knowledge_body["quiz"]["source_type"] == "knowledge_base"
    assert "2 份文档" in knowledge_body["quiz"]["source_label"]
    stored = env.session.get(Quiz, knowledge_body["quiz"]["id"])
    assert stored is not None
    citations = [
        question.get("citation") or {}
        for question in json.loads(stored.questions_json)
    ]
    cited_ids = {citation.get("document_id") for citation in citations}
    assert cited_ids <= {doc_a.id, doc_b.id}
    assert doc_c.id not in cited_ids

    single = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "document",
            "document_id": doc_a.id,
            "count": 1,
            "question_types": ["single_choice"],
            "abandon_active": True,
        },
    )
    assert single.status_code == 200, single.text
    assert single.json()["quiz"]["source_type"] == "document"
    assert single.json()["quiz"]["document_id"] == doc_a.id

    not_ready = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "document",
            "document_id": doc_c.id,
            "abandon_active": True,
        },
    )
    assert not_ready.status_code == 409
    assert not_ready.json()["detail"] == QUIZ_DOCUMENT_NOT_READY

    calls_before_custom = len(env.processor.calls)
    custom = env.client.post(
        "/api/quiz/generate",
        json={
            "source_type": "custom_text",
            "custom_text": CUSTOM_TEXT,
            "count": 1,
            "question_types": ["single_choice"],
            "abandon_active": True,
        },
    )
    assert custom.status_code == 200, custom.text
    custom_body = custom.json()
    assert custom_body["quiz"]["source_type"] == "custom_text"
    assert custom_body["quiz"]["document_id"] is None
    custom_quiz = env.session.get(Quiz, custom_body["quiz"]["id"])
    assert custom_quiz is not None
    assert custom_quiz.source_excerpt == CUSTOM_TEXT[:300]
    assert len(env.processor.calls) == calls_before_custom
    assert len(list(env.session.scalars(select(Document)))) == document_count


def test_custom_text_shorter_than_50_characters_is_rejected(env) -> None:
    response = env.client.post(
        "/api/quiz/generate",
        json={"source_type": "custom_text", "custom_text": "太短了"},
    )

    assert response.status_code == 422


# ---------------------------------------------------------------------------
# Dashboard statistics
# ---------------------------------------------------------------------------
def _completed_attempt(
    env: SimpleNamespace, quiz: Quiz, *, score: int, duration: int
) -> QuizAttempt:
    now = datetime.now(UTC)
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        owner_id=env.user.id,
        status="completed",
        submitted_reason="manual",
        started_at=now,
        completed_at=now,
        duration_seconds=duration,
        answers_json="[]",
        grading_json="[]",
        score_percent=score,
    )
    env.session.add(attempt)
    return attempt


def test_stats_follow_best_scores_and_completed_attempts(env) -> None:
    easy = _insert_quiz(
        env,
        [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])],
        difficulty="easy",
    )
    hard = _insert_quiz(
        env,
        [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])],
        difficulty="hard",
    )
    _insert_quiz(
        env,
        [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])],
        difficulty="medium",
    )
    _completed_attempt(env, easy, score=60, duration=100)
    _completed_attempt(env, easy, score=80, duration=120)
    _completed_attempt(env, hard, score=40, duration=60)
    env.session.commit()

    response = env.client.get("/api/quiz/stats")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total_quizzes"] == 3
    assert body["completed_quizzes"] == 2
    assert body["completion_rate"] == pytest.approx(round(2 / 3, 4))
    assert body["average_best_score"] == pytest.approx(60.0)
    assert body["total_duration_seconds"] == 280
    assert body["difficulty_distribution"] == {"easy": 1, "medium": 1, "hard": 1}


def test_list_returns_completed_attempt_summaries(env) -> None:
    quiz = _insert_quiz(env, [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])])
    _completed_attempt(env, quiz, score=70, duration=42)
    env.session.commit()

    response = env.client.get("/api/quiz")

    assert response.status_code == 200
    quizzes = response.json()["quizzes"]
    assert quizzes[0]["id"] == quiz.id
    assert quizzes[0]["attempts"][0]["score_percent"] == 70
    assert quizzes[0]["attempts"][0]["duration_seconds"] == 42


def test_delete_quiz_cascades_attempts(env) -> None:
    quiz = _insert_quiz(env, [_question("single_choice", ["甲", "乙", "丙", "丁"], [0])])
    attempt = _completed_attempt(env, quiz, score=70, duration=10)
    env.session.commit()
    attempt_id = attempt.id

    deleted = env.client.delete(f"/api/quiz/{quiz.id}")

    assert deleted.status_code == 204
    env.session.expire_all()
    assert env.session.get(Quiz, quiz.id) is None
    assert env.session.get(QuizAttempt, attempt_id) is None
    assert env.client.delete("/api/quiz/missing").status_code == 404
