from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.db.database import Database, get_db
from app.db.models import User
from app.main import app


@pytest.fixture
def auth_api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, Database]]:
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "test-secret-with-at-least-thirty-two-characters",
    )
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "100")
    get_settings.cache_clear()
    database = Database(f"sqlite:///{(tmp_path / 'auth.db').as_posix()}")
    database.create_all()
    session = database.session()

    def override_get_db() -> Iterator[Session]:
        yield session

    app.dependency_overrides[get_db] = override_get_db
    client = TestClient(app)
    try:
        yield client, session, database
    finally:
        app.dependency_overrides.clear()
        session.close()
        database.dispose()
        get_settings.cache_clear()
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        monkeypatch.delenv("AUTH_RATE_LIMIT_PER_MINUTE", raising=False)


def test_register_login_and_protected_route(auth_api) -> None:
    client, session, _ = auth_api

    registered = client.post(
        "/api/auth/register",
        json={"email": "analyst@example.com", "password": "strong-password-123"},
    )

    assert registered.status_code == 201, registered.text
    token = registered.json()["access_token"]
    user = session.scalar(select(User))
    assert user is not None
    assert user.email == "analyst@example.com"
    assert user.password_hash != "strong-password-123"

    login = client.post(
        "/api/auth/login",
        json={"email": "analyst@example.com", "password": "strong-password-123"},
    )
    assert login.status_code == 200
    assert login.json()["token_type"] == "bearer"

    documents = client.get(
        "/api/documents",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert documents.status_code == 200
    assert documents.json()["total"] == 0


def test_authentication_failures_are_reported_safely(auth_api) -> None:
    client, session, _ = auth_api
    payload = {"email": "user@example.com", "password": "strong-password-123"}
    assert client.post("/api/auth/register", json=payload).status_code == 201

    duplicate = client.post("/api/auth/register", json=payload)
    invalid_login = client.post(
        "/api/auth/login",
        json={"email": payload["email"], "password": "wrong-password"},
    )
    unauthorized = client.get("/api/documents")
    invalid_token = client.get(
        "/api/documents",
        headers={"Authorization": "Bearer not-a-token"},
    )

    assert duplicate.status_code == 409
    assert invalid_login.status_code == 401
    assert unauthorized.status_code == 401
    assert invalid_token.status_code == 401
    assert session.scalar(select(func.count()).select_from(User)) == 1


def test_login_is_rate_limited_per_client(auth_api) -> None:
    client, _, _ = auth_api
    client.post(
        "/api/auth/register",
        json={"email": "limits@example.com", "password": "strong-password-123"},
    )
    rate_limiter.reset()
    get_settings().auth_rate_limit_per_minute = 1

    first = client.post(
        "/api/auth/login",
        json={"email": "limits@example.com", "password": "strong-password-123"},
    )
    second = client.post(
        "/api/auth/login",
        json={"email": "limits@example.com", "password": "strong-password-123"},
    )

    assert first.status_code == 200
    assert second.status_code == 429
    assert int(second.headers["Retry-After"]) >= 1
