"""HTTP contract tests for the T6 quiz router.

The service layer is swapped for a small fake so each case asserts only how
the router wires payloads, status codes and error translation. Real grading,
state transitions and source selection live in ``test_quiz_lifecycle.py``.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limiter
from app.db.models import User
from app.main import app
from app.models.schemas import (
    QuizAttemptResponse,
    QuizGenerateResponse,
    QuizListResponse,
    QuizStatsResponse,
    QuizSummaryResponse,
)
from app.routers import quiz as quiz_router
from app.services.quiz_service import (
    ACTIVE_ATTEMPT_EXISTS,
    ATTEMPT_NOT_ACTIVE,
    QUIZ_ATTEMPT_NOT_FOUND,
    QUIZ_DOCUMENT_NOT_FOUND,
    QUIZ_PROVIDER_UNAVAILABLE,
    ActiveAttemptExistsError,
    AttemptStateError,
    QuizAttemptNotFoundError,
    QuizDocumentNotFoundError,
    QuizGenerationError,
    QuizSourceError,
)
from app.services.rag_service import ProviderGenerationError, ProviderUnavailableError

OWNER_ID = "user-1"


def _quiz_summary() -> QuizSummaryResponse:
    return QuizSummaryResponse(
        id="quiz-1",
        title="综合测验",
        source_type="knowledge_base",
        source_label="知识库（1 份文档）",
        difficulty="medium",
        question_types=["single_choice", "true_false"],
        question_count=2,
        generated_by="fallback",
        created_at=datetime(2026, 12, 2, tzinfo=UTC),
    )


def _attempt_response() -> QuizAttemptResponse:
    return QuizAttemptResponse(
        id="attempt-1",
        quiz_id="quiz-1",
        quiz_title="综合测验",
        source_type="knowledge_base",
        source_label="知识库（1 份文档）",
        status="in_progress",
        started_at=datetime(2026, 12, 2, tzinfo=UTC),
        question_count=2,
    )


def _generate_response() -> QuizGenerateResponse:
    attempt = _attempt_response()
    return QuizGenerateResponse(
        quiz=_quiz_summary(),
        attempt=attempt,
        questions=attempt.questions,
        source_documents=["handbook.pdf"],
        generated_by="fallback",
        message="",
    )


class FakeService:
    def __init__(self) -> None:
        self.generate_calls: list[tuple[str, Any]] = []
        self.deleted: list[tuple[str, str]] = []
        self.active: QuizAttemptResponse | None = None
        self.generate_error: Exception | None = None
        self.attempt_error: Exception | None = None

    def generate(self, *, owner_id: str, request: Any) -> QuizGenerateResponse:
        self.generate_calls.append((owner_id, request))
        if self.generate_error is not None:
            raise self.generate_error
        return _generate_response()

    def list_quizzes(self, *, owner_id: str) -> QuizListResponse:
        return QuizListResponse(quizzes=[], total=0)

    def stats(self, *, owner_id: str) -> QuizStatsResponse:
        return QuizStatsResponse()

    def get_active_attempt(self, *, owner_id: str) -> QuizAttemptResponse | None:
        return self.active

    def create_attempt(self, *, owner_id: str, quiz_id: str) -> QuizAttemptResponse:
        return _attempt_response()

    def get_attempt(self, *, owner_id: str, attempt_id: str) -> QuizAttemptResponse:
        if self.attempt_error is not None:
            raise self.attempt_error
        return _attempt_response()

    def patch_attempt(self, *, owner_id: str, attempt_id: str, request: Any) -> QuizAttemptResponse:
        if self.attempt_error is not None:
            raise self.attempt_error
        return _attempt_response()

    def submit_attempt(
        self, *, owner_id: str, attempt_id: str, request: Any
    ) -> QuizAttemptResponse:
        return _attempt_response()

    def abandon_attempt(self, *, owner_id: str, attempt_id: str) -> QuizAttemptResponse:
        return _attempt_response()

    def delete_quiz(self, *, owner_id: str, quiz_id: str) -> None:
        self.deleted.append((owner_id, quiz_id))


@pytest.fixture
def service() -> FakeService:
    return FakeService()


@pytest.fixture
def api(service: FakeService, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, quiz_rate_limit_per_minute=10)
    monkeypatch.setattr(quiz_router, "get_settings", lambda: settings)
    rate_limiter.reset()

    user = User(id=OWNER_ID, email="owner@example.com", password_hash="x", role="member")
    app.dependency_overrides[get_current_user] = lambda: user
    app.dependency_overrides[quiz_router.get_quiz_service] = lambda: service
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        rate_limiter.reset()


def test_generate_passes_the_parsed_request(api, service) -> None:
    response = api.post(
        "/api/quiz/generate",
        json={
            "source_type": "custom_text",
            "custom_text": "这段自定义文本需要至少五十个字符，" * 3,
            "count": 3,
            "difficulty": "hard",
            "question_types": ["multiple_choice"],
            "abandon_active": True,
        },
    )

    assert response.status_code == 200
    body = response.json()
    assert body["generated_by"] == "fallback"
    # The persisted shape links the fresh quiz to its first attempt.
    assert body["quiz"]["id"] == "quiz-1"
    assert body["attempt"]["quiz_id"] == "quiz-1"
    assert body["attempt"]["status"] == "in_progress"
    assert isinstance(body["questions"], list)
    assert body["source_documents"] == ["handbook.pdf"]
    owner_id, request = service.generate_calls[0]
    assert owner_id == OWNER_ID
    assert request.source_type == "custom_text"
    assert request.count == 3
    assert request.difficulty == "hard"
    assert request.question_types == ["multiple_choice"]
    assert request.abandon_active is True


def test_generate_maps_an_unknown_document_to_404(api, service) -> None:
    service.generate_error = QuizDocumentNotFoundError("missing")
    response = api.post("/api/quiz/generate", json={"document_id": "missing"})

    assert response.status_code == 404
    assert response.json()["detail"] == QUIZ_DOCUMENT_NOT_FOUND


def test_generate_maps_an_empty_source_to_409(api, service) -> None:
    service.generate_error = QuizSourceError("知识库中还没有可用于出题的文档内容。")
    response = api.post("/api/quiz/generate", json={})

    assert response.status_code == 409
    assert "请先上传" not in response.json()["detail"]
    assert "知识库" in response.json()["detail"]


def test_generate_maps_an_unconfigured_provider_to_409(api, service) -> None:
    service.generate_error = ProviderUnavailableError("deepseek")
    response = api.post("/api/quiz/generate", json={"provider": "deepseek"})

    assert response.status_code == 409
    assert response.json()["detail"] == QUIZ_PROVIDER_UNAVAILABLE


def test_generate_maps_a_provider_failure_to_502_without_fallback(api, service) -> None:
    service.generate_error = ProviderGenerationError("deepseek")
    response = api.post("/api/quiz/generate", json={"provider": "deepseek"})

    assert response.status_code == 502


def test_generate_maps_no_valid_question_to_502(api, service) -> None:
    service.generate_error = QuizGenerationError("no questions")
    response = api.post("/api/quiz/generate", json={})

    assert response.status_code == 502


def test_generate_reports_the_active_attempt(api, service) -> None:
    service.generate_error = ActiveAttemptExistsError(
        {"id": "attempt-9", "quiz_id": "quiz-9", "quiz_title": "旧题卷"}
    )
    response = api.post("/api/quiz/generate", json={})

    assert response.status_code == 409
    detail = response.json()["detail"]
    assert detail["message"] == ACTIVE_ATTEMPT_EXISTS
    assert detail["active_attempt"]["id"] == "attempt-9"


def test_generate_validates_the_requested_count(api) -> None:
    assert api.post("/api/quiz/generate", json={"count": 0}).status_code == 422
    assert api.post("/api/quiz/generate", json={"count": 21}).status_code == 422


def test_generate_is_rate_limited(api, monkeypatch) -> None:
    monkeypatch.setattr(
        quiz_router,
        "get_settings",
        lambda: Settings(_env_file=None, quiz_rate_limit_per_minute=2),
    )
    assert api.post("/api/quiz/generate", json={}).status_code == 200
    assert api.post("/api/quiz/generate", json={}).status_code == 200
    assert api.post("/api/quiz/generate", json={}).status_code == 429


def test_active_attempt_returns_null_when_none_is_open(api, service) -> None:
    service.active = None
    response = api.get("/api/quiz/attempts/active")

    assert response.status_code == 200
    assert response.json() is None


def test_delete_quiz_returns_204(api, service) -> None:
    response = api.delete("/api/quiz/quiz-1")

    assert response.status_code == 204
    assert response.content == b""
    assert service.deleted == [(OWNER_ID, "quiz-1")]


def test_get_attempt_maps_a_missing_attempt_to_404(api, service) -> None:
    service.attempt_error = QuizAttemptNotFoundError("missing")
    response = api.get("/api/quiz/attempts/missing")

    assert response.status_code == 404
    assert response.json()["detail"] == QUIZ_ATTEMPT_NOT_FOUND


def test_patch_attempt_returns_the_updated_attempt(api, service) -> None:
    response = api.patch("/api/quiz/attempts/attempt-1", json={"active_seconds": 5})

    assert response.status_code == 200
    assert response.json()["id"] == "attempt-1"


def test_patch_attempt_maps_a_finished_attempt_to_409(api, service) -> None:
    service.attempt_error = AttemptStateError(ATTEMPT_NOT_ACTIVE)
    response = api.patch("/api/quiz/attempts/attempt-1", json={"active_seconds": 5})

    assert response.status_code == 409
    assert response.json()["detail"] == ATTEMPT_NOT_ACTIVE
