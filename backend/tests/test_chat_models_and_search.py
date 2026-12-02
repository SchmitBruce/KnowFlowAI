"""T4: model catalog, explicit provider selection and server-side search."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.dependencies import get_current_user
from app.db.database import Database, get_db
from app.db.models import ChatMessage, Conversation, Document, User, utc_now
from app.main import app
from app.models.schemas import SourceChunk
from app.routers import chat
from app.services.rag_service import (
    GenerationResult,
    ProviderGenerationError,
    ProviderUnavailableError,
    RAGService,
)


class _EmptyProcessor:
    """Minimal document processor: retrieval returns no chunks."""

    openai_client = None

    def get_chunk_count(self, *, owner_id: str, document_id: str | None = None) -> int:
        return 0

    def get_all_chunks(
        self, *, owner_id: str, document_id: str | None = None
    ) -> list[Any]:
        return []

    def search_documents(
        self,
        query: str,
        n_results: int,
        document_id: str | None = None,
        *,
        owner_id: str,
    ) -> list[Any]:
        return []

    def list_chunks(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        limit: int = 10,
    ) -> list[Any]:
        return []


class _StreamingRag:
    """Streams a fixed answer and reports an explicit provider signature."""

    def __init__(self, provider_model: str = "deepseek/deepseek-chat") -> None:
        self.provider_model = provider_model
        self.providers: list[str | None] = []

    def provider_model_for(self, provider: str | None) -> str:
        if provider is not None:
            return f"{provider}/planned"
        return self.provider_model

    def retrieve(
        self,
        message: str,
        document_id: str | None = None,
        *,
        owner_id: str,
        document_page_count: int | None = None,
    ) -> tuple[list[Any], None]:
        return [], None

    def build_sources(self, chunks: list[Any]) -> list[SourceChunk]:
        return []

    def stream_answer(
        self,
        message: str,
        chunks: list[Any],
        history: list[dict[str, str]] | None = None,
        *,
        coverage: Any = None,
        provider: str | None = None,
        result: GenerationResult | None = None,
    ) -> Iterator[str]:
        self.providers.append(provider)
        if result is not None:
            result.provider_model = self.provider_model
        yield "Grounded "
        yield "answer."


class _BatchRag:
    """Batch stand-in that reports an explicit provider signature."""

    def __init__(self) -> None:
        self.providers: list[str | None] = []

    def query(
        self,
        message: str,
        history: list[dict[str, str]],
        document_id: str | None,
        *,
        owner_id: str,
        provider: str | None = None,
        result: GenerationResult | None = None,
    ) -> tuple[str, list[SourceChunk]]:
        self.providers.append(provider)
        if result is not None:
            result.provider_model = "deepseek/deepseek-chat"
        return "Batch answer", []


def _settings(**overrides: Any) -> Settings:
    """Build settings with every key cleared unless the test sets one.

    Passing ``_env_file=None`` only skips ``backend/.env``; real environment
    variables would still leak in, so the unconfigured default is explicit.
    """
    values: dict[str, Any] = {
        "google_api_key": None,
        "openai_api_key": None,
        "deepseek_api_key": None,
        "llm_provider_order": "deepseek,gemini,openai",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


def _user(session: Session, email: str = "models@example.com") -> User:
    user = User(email=email, password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def _document(session: Session, owner_id: str, filename: str) -> Document:
    document = Document(
        owner_id=owner_id,
        original_filename=filename,
        stored_filename=f"{filename}.stored",
        file_path=filename,
        status="ready",
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    return document


def _conversation(
    session: Session,
    owner_id: str,
    title: str,
    *,
    document_id: str | None = None,
    messages: list[tuple[str, str]] | None = None,
) -> Conversation:
    conversation = Conversation(
        owner_id=owner_id,
        document_id=document_id,
        title=title,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    session.add(conversation)
    for role, content in messages or []:
        session.add(
            ChatMessage(
                conversation=conversation,
                role=role,
                content=content,
                sources_json="[]",
            )
        )
    session.commit()
    session.refresh(conversation)
    return conversation


@pytest.fixture
def env(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Database, User]]:
    database = Database(f"sqlite:///{(tmp_path / 't4.db').as_posix()}")
    database.create_all()
    setup = database.session()
    user = _user(setup)
    setup.close()

    # Every test gets a deterministic generator: the module-level service would
    # otherwise hit the real provider/vector store for the first stored turn.
    monkeypatch.setattr(chat, "rag_service", _BatchRag())

    def override_get_db() -> Iterator[Session]:
        request_session = database.session()
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: user
    client = TestClient(app)
    try:
        yield client, database, user
    finally:
        app.dependency_overrides.clear()
        database.dispose()


def _parse_sse(body: str) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        lines = block.split("\n")
        assert len(lines) == 2, f"unexpected frame: {block!r}"
        events.append((lines[0][7:], json.loads(lines[1][6:])))
    return events


# --- model catalog ---------------------------------------------------------


def test_models_endpoint_reports_availability_without_leaking_keys(
    env: tuple[TestClient, Database, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = env
    settings = _settings(
        deepseek_api_key="sk-secret-deepseek",
        google_api_key=None,
        openai_api_key=None,
    )
    monkeypatch.setattr(chat, "rag_service", RAGService(settings=settings))

    response = client.get("/api/chat/models")

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["default_provider"] == "deepseek"
    assert body["offline_mode"] is False
    assert [item["provider"] for item in body["models"]] == [
        "deepseek",
        "gemini",
        "openai",
    ]
    availability = {item["provider"]: item["available"] for item in body["models"]}
    assert availability == {"deepseek": True, "gemini": False, "openai": False}
    assert "sk-secret-deepseek" not in response.text


def test_models_endpoint_reports_offline_mode_without_any_key(
    env: tuple[TestClient, Database, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _, _ = env
    monkeypatch.setattr(chat, "rag_service", RAGService(settings=_settings()))

    body = client.get("/api/chat/models").json()

    assert body["default_provider"] is None
    assert body["offline_mode"] is True
    assert all(item["available"] is False for item in body["models"])


def test_models_endpoint_requires_a_token(
    tmp_path: Path,
) -> None:
    database = Database(f"sqlite:///{(tmp_path / 'anon.db').as_posix()}")
    database.create_all()

    def override_get_db() -> Iterator[Session]:
        request_session = database.session()
        try:
            yield request_session
        finally:
            request_session.close()

    app.dependency_overrides.clear()
    app.dependency_overrides[get_db] = override_get_db
    try:
        assert TestClient(app).get("/api/chat/models").status_code == 401
    finally:
        app.dependency_overrides.clear()
        database.dispose()


# --- explicit provider selection ------------------------------------------


def test_explicit_unconfigured_provider_returns_409(
    env: tuple[TestClient, Database, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, database, _ = env
    monkeypatch.setattr(
        chat,
        "rag_service",
        RAGService(settings=_settings(), processor=_EmptyProcessor()),
    )

    response = client.post(
        "/api/chat/",
        json={"message": "hello", "provider": "gemini"},
    )
    stream = client.post(
        "/api/chat/stream",
        json={"message": "hello", "provider": "gemini"},
    )

    assert response.status_code == 409, response.text
    assert stream.status_code == 409, stream.text
    assert "该模型未配置密钥" in stream.json()["detail"]
    with database.session() as session:
        assert session.scalar(select(func.count()).select_from(Conversation)) == 0


def test_explicit_provider_failure_never_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        deepseek_api_key="sk-deepseek",
        google_api_key="gm-key",
    )
    service = RAGService(settings=settings, processor=_EmptyProcessor())
    fallback_calls: list[str] = []
    monkeypatch.setattr(service, "_generate_with_deepseek", lambda prompt: None)
    monkeypatch.setattr(
        service,
        "_generate_with_gemini",
        lambda prompt: fallback_calls.append("gemini") or "from gemini",
    )

    with pytest.raises(ProviderGenerationError):
        service.generate_response("Question", [], provider="deepseek")
    assert fallback_calls == []


def test_explicit_stream_provider_failure_never_falls_back(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(
        deepseek_api_key="sk-deepseek",
        google_api_key="gm-key",
    )
    service = RAGService(settings=settings, processor=_EmptyProcessor())
    fallback_calls: list[str] = []

    def broken(prompt: str) -> Iterator[str]:
        yield "partial "
        raise RuntimeError("deepseek dropped")

    monkeypatch.setattr(service, "_stream_with_deepseek", broken)
    monkeypatch.setattr(
        service,
        "_stream_with_gemini",
        lambda prompt: fallback_calls.append("gemini") or iter(["gemini"]),
    )

    with pytest.raises(RuntimeError, match="deepseek dropped"):
        list(service.stream_answer("Question", [], provider="deepseek"))
    assert fallback_calls == []


def test_unconfigured_provider_is_rejected_before_generation() -> None:
    service = RAGService(settings=_settings(), processor=_EmptyProcessor())

    with pytest.raises(ProviderUnavailableError):
        service.provider_model_for("openai")


# --- conversation scope is immutable --------------------------------------


def test_stored_conversation_rejects_a_different_document(
    env: tuple[TestClient, Database, User],
) -> None:
    client, database, user = env
    with database.session() as session:
        first = _document(session, user.id, "first.pdf")
        second = _document(session, user.id, "second.pdf")
    first_id, second_id = first.id, second.id
    started = client.post(
        "/api/chat/",
        json={"message": "First question", "document_id": first_id},
    )
    conversation_id = started.json()["conversation_id"]

    response = client.post(
        "/api/chat/",
        json={
            "message": "Second question",
            "conversation_id": conversation_id,
            "document_id": second_id,
        },
    )

    assert response.status_code == 409, response.text
    assert "文档" in response.json()["detail"]


def test_document_scope_cannot_be_attached_after_creation(
    env: tuple[TestClient, Database, User],
) -> None:
    client, database, user = env
    with database.session() as session:
        document = _document(session, user.id, "late.pdf")
    first = client.post("/api/chat/", json={"message": "Global question"})
    conversation_id = first.json()["conversation_id"]

    response = client.post(
        "/api/chat/",
        json={
            "message": "Now read this",
            "conversation_id": conversation_id,
            "document_id": document.id,
        },
    )

    assert response.status_code == 409, response.text


# --- streaming provider signature -----------------------------------------


def test_stream_reports_and_persists_the_provider_model(
    env: tuple[TestClient, Database, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, database, _ = env
    fake = _StreamingRag()
    monkeypatch.setattr(chat, "rag_service", fake)

    response = client.post(
        "/api/chat/stream",
        json={"message": "Explain", "provider": "deepseek"},
    )

    assert response.status_code == 200, response.text
    assert response.headers["x-accel-buffering"] == "no"
    events = _parse_sse(response.text)
    assert events[0][0] == "start"
    assert events[0][1]["provider_model"] == "deepseek/planned"
    assert events[-1][0] == "close"
    assert events[-1][1]["provider_model"] == "deepseek/deepseek-chat"
    assert fake.providers == ["deepseek"]

    conversation_id = events[0][1]["conversation_id"]
    stored = client.get(f"/api/chat/{conversation_id}").json()
    assert stored["messages"][1]["provider_model"] == "deepseek/deepseek-chat"
    with database.session() as session:
        assistant = session.scalar(
            select(ChatMessage).where(
                ChatMessage.conversation_id == conversation_id,
                ChatMessage.role == "assistant",
            )
        )
        assert assistant is not None
        assert assistant.provider_model == "deepseek/deepseek-chat"


def test_batch_chat_persists_the_provider_model(
    env: tuple[TestClient, Database, User],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, database, _ = env
    fake = _BatchRag()
    monkeypatch.setattr(chat, "rag_service", fake)

    response = client.post(
        "/api/chat/",
        json={"message": "Explain", "provider": "deepseek"},
    )

    assert response.status_code == 200, response.text
    assert fake.providers == ["deepseek"]
    conversation_id = response.json()["conversation_id"]
    stored = client.get(f"/api/chat/{conversation_id}").json()
    assert stored["messages"][1]["provider_model"] == "deepseek/deepseek-chat"


# --- server-side search ----------------------------------------------------


def test_search_matches_title_document_and_message_body(
    env: tuple[TestClient, Database, User],
) -> None:
    client, database, user = env
    with database.session() as session:
        handbook = _document(session, user.id, "Security Handbook.pdf")
        data: dict[str, str] = {}
        data["title"] = _conversation(
            session, user.id, "Retention review"
        ).id
        data["document"] = _conversation(
            session,
            user.id,
            "Weekly notes",
            document_id=handbook.id,
        ).id
        data["message"] = _conversation(
            session,
            user.id,
            "Random thoughts",
            messages=[
                ("user", "Something unrelated"),
                (
                    "assistant",
                    "The policy describes quantum encryption for stored archives.",
                ),
            ],
        ).id
        data["other"] = _conversation(session, user.id, "Unrelated thread").id

    title_hits = client.get("/api/chat/", params={"q": "retention"}).json()
    assert [item["id"] for item in title_hits["conversations"]] == [data["title"]]
    assert title_hits["conversations"][0]["matched_snippet"] is None

    document_hits = client.get("/api/chat/", params={"q": "security"}).json()
    assert [item["id"] for item in document_hits["conversations"]] == [
        data["document"]
    ]
    assert document_hits["conversations"][0]["matched_snippet"] is None

    message_hits = client.get("/api/chat/", params={"q": "QUANTUM"}).json()
    assert [item["id"] for item in message_hits["conversations"]] == [data["message"]]
    snippet = message_hits["conversations"][0]["matched_snippet"]
    assert snippet is not None
    assert "quantum encryption" in snippet
    assert len(snippet) <= 82

    assert data["other"] not in {
        item["id"]
        for item in client.get("/api/chat/").json()["conversations"]
        if item["matched_snippet"] is not None
    }


def test_search_stays_inside_the_owner_boundary(
    env: tuple[TestClient, Database, User],
) -> None:
    client, database, user = env
    with database.session() as session:
        other = _user(session, "other@example.com")
        _conversation(
            session,
            other.id,
            "Hidden",
            messages=[("user", "quantum secret")],
        )

    body = client.get("/api/chat/", params={"q": "quantum"}).json()

    assert body["conversations"] == []
    assert body["total"] == 0


# --- startup schema backfill ----------------------------------------------


def test_startup_adds_the_provider_model_column_idempotently(tmp_path: Path) -> None:
    url = f"sqlite:///{(tmp_path / 'legacy.db').as_posix()}"
    engine = create_engine(url)
    with engine.begin() as connection:
        connection.execute(
            text(
                "CREATE TABLE chat_messages ("
                "id VARCHAR(36) PRIMARY KEY, "
                "conversation_id VARCHAR(36) NOT NULL, "
                "role VARCHAR(16) NOT NULL, "
                "content TEXT NOT NULL, "
                "sources_json TEXT NOT NULL DEFAULT '[]', "
                "created_at TIMESTAMP NOT NULL)"
            )
        )
    engine.dispose()

    database = Database(url)
    try:
        database.create_all()
        columns = {
            column["name"]: column
            for column in inspect(database.engine).get_columns("chat_messages")
        }
        assert "provider_model" in columns
        assert str(columns["provider_model"]["type"]) == "VARCHAR(64)"

        # A second startup must not fail or duplicate the column.
        database.create_all()
        assert (
            len(inspect(database.engine).get_columns("chat_messages"))
            == len(columns)
        )
    finally:
        database.dispose()
