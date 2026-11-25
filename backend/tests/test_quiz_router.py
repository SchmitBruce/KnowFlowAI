from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import rate_limiter
from app.db.database import Database, get_db
from app.db.models import User
from app.main import app
from app.models.schemas import QuizQuestion, QuizResponse
from app.routers import quiz


@pytest.fixture
def api(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    settings = Settings(_env_file=None, upload_dir=tmp_path / "uploads")
    monkeypatch.setattr(quiz, "get_settings", lambda: settings)

    database = Database(f"sqlite:///{(tmp_path / 'quiz.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = User(email="owner@example.com", password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    rate_limiter.reset()

    def override_get_db() -> Iterator[object]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        yield client
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()


def _question(number: int) -> QuizQuestion:
    return QuizQuestion(
        question=f"第 {number} 题的留存期是多少年？",
        options=["七年", "三年", "十年", "三十天"],
        answer_index=0,
        explanation="文档写明七年。",
        source_document="handbook.pdf",
        source_page=1,
    )


def test_generate_returns_structured_questions(api, monkeypatch) -> None:
    def fake_generate(**kwargs):
        assert kwargs["count"] == 3
        assert kwargs["difficulty"] == "medium"
        return QuizResponse(
            questions=[_question(1), _question(2), _question(3)],
            source_documents=["handbook.pdf"],
            generated_by="llm",
        )

    monkeypatch.setattr(quiz.quiz_service, "generate", fake_generate)

    response = api.post(
        "/api/quiz/generate",
        json={"count": 3, "difficulty": "medium"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["generated_by"] == "llm"
    assert len(body["questions"]) == 3
    assert body["questions"][0]["options"] == ["七年", "三年", "十年", "三十天"]
    assert body["questions"][0]["source_document"] == "handbook.pdf"


def test_generate_rejects_an_unknown_document(api) -> None:
    response = api.post("/api/quiz/generate", json={"document_id": "missing"})

    assert response.status_code == 404
    assert "未找到该文档" in response.json()["detail"]


def test_generate_answers_409_when_there_is_nothing_to_quiz_from(api, monkeypatch) -> None:
    def raise_empty(**kwargs):
        raise LookupError("知识库中还没有可用于出题的文档内容，请先上传并完成索引。")

    monkeypatch.setattr(quiz.quiz_service, "generate", raise_empty)

    response = api.post("/api/quiz/generate", json={})

    assert response.status_code == 409
    assert "请先上传" in response.json()["detail"]


def test_generate_validates_the_requested_count(api) -> None:
    assert api.post("/api/quiz/generate", json={"count": 0}).status_code == 422
    assert api.post("/api/quiz/generate", json={"count": 21}).status_code == 422


def test_generate_is_rate_limited(api, monkeypatch) -> None:
    monkeypatch.setattr(
        quiz.quiz_service,
        "generate",
        lambda **kwargs: QuizResponse(
            questions=[_question(1)], source_documents=[], generated_by="fallback"
        ),
    )
    settings = Settings(_env_file=None)
    for _ in range(settings.quiz_rate_limit_per_minute):
        assert api.post("/api/quiz/generate", json={}).status_code == 200

    assert api.post("/api/quiz/generate", json={}).status_code == 429
