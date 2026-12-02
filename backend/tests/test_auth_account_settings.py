"""Account settings endpoints and startup schema backfill (Issue #8)."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.rate_limit import rate_limiter
from app.db.database import Database, get_db
from app.db.models import User
from app.main import app

EMAIL = "settings@example.com"
INITIAL_PASSWORD = "initial-password-123"
NEW_PASSWORD = "brand-new-password-456"


@pytest.fixture
def account_api(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> Iterator[tuple[TestClient, Session, Database]]:
    monkeypatch.setenv(
        "JWT_SECRET_KEY",
        "test-secret-with-at-least-thirty-two-characters",
    )
    monkeypatch.setenv("AUTH_RATE_LIMIT_PER_MINUTE", "100")
    get_settings.cache_clear()
    rate_limiter.reset()
    database = Database(f"sqlite:///{(tmp_path / 'account.db').as_posix()}")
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
        rate_limiter.reset()
        monkeypatch.delenv("JWT_SECRET_KEY", raising=False)
        monkeypatch.delenv("AUTH_RATE_LIMIT_PER_MINUTE", raising=False)


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register(client: TestClient) -> str:
    response = client.post(
        "/api/auth/register",
        json={"email": EMAIL, "password": INITIAL_PASSWORD},
    )
    assert response.status_code == 201, response.text
    token: str = response.json()["access_token"]
    return token


def test_me_returns_current_account(account_api) -> None:
    client, _, _ = account_api
    token = _register(client)

    response = client.get("/api/auth/me", headers=_auth(token))

    assert response.status_code == 200
    body = response.json()
    assert body["email"] == EMAIL
    assert body["preferred_llm_provider"] is None


def test_me_requires_a_token(account_api) -> None:
    client, _, _ = account_api

    assert client.get("/api/auth/me").status_code == 401


def test_me_rejects_revoked_token_version(account_api) -> None:
    client, session, _ = account_api
    token = _register(client)

    user = session.scalar(select(User))
    assert user is not None
    user.token_version += 1
    session.commit()

    assert client.get("/api/auth/me", headers=_auth(token)).status_code == 401


def test_update_preferences_sets_clears_and_rejects_unknown(account_api) -> None:
    client, session, _ = account_api
    token = _register(client)

    set_response = client.patch(
        "/api/auth/preferences",
        json={"preferred_llm_provider": "gemini"},
        headers=_auth(token),
    )
    assert set_response.status_code == 200, set_response.text
    assert set_response.json()["preferred_llm_provider"] == "gemini"
    user = session.scalar(select(User))
    assert user is not None and user.preferred_llm_provider == "gemini"

    clear_response = client.patch(
        "/api/auth/preferences",
        json={"preferred_llm_provider": None},
        headers=_auth(token),
    )
    assert clear_response.status_code == 200
    assert clear_response.json()["preferred_llm_provider"] is None

    invalid = client.patch(
        "/api/auth/preferences",
        json={"preferred_llm_provider": "anthropic"},
        headers=_auth(token),
    )
    assert invalid.status_code == 422


def test_change_password_rejects_wrong_current_password(account_api) -> None:
    client, _, _ = account_api
    token = _register(client)

    response = client.post(
        "/api/auth/password",
        json={"current_password": "wrong-password", "new_password": NEW_PASSWORD},
        headers=_auth(token),
    )

    # 400, not 401: a wrong current password must not log the user out.
    assert response.status_code == 400
    assert response.json()["detail"] == "当前密码不正确"


def test_change_password_rejects_unchanged_password(account_api) -> None:
    client, _, _ = account_api
    token = _register(client)

    response = client.post(
        "/api/auth/password",
        json={
            "current_password": INITIAL_PASSWORD,
            "new_password": INITIAL_PASSWORD,
        },
        headers=_auth(token),
    )

    assert response.status_code == 400
    assert response.json()["detail"] == "新密码不能与当前密码相同"


def test_change_password_rejects_short_new_password(account_api) -> None:
    client, _, _ = account_api
    token = _register(client)

    response = client.post(
        "/api/auth/password",
        json={"current_password": INITIAL_PASSWORD, "new_password": "too-short"},
        headers=_auth(token),
    )

    assert response.status_code == 422


def test_change_password_rotates_token_and_revokes_old(account_api) -> None:
    client, session, _ = account_api
    old_token = _register(client)

    response = client.post(
        "/api/auth/password",
        json={"current_password": INITIAL_PASSWORD, "new_password": NEW_PASSWORD},
        headers=_auth(old_token),
    )

    assert response.status_code == 200, response.text
    new_token = response.json()["access_token"]
    assert new_token != old_token

    user = session.scalar(select(User))
    assert user is not None and user.token_version == 1

    # The old token is revoked immediately; the fresh one still works.
    assert client.get("/api/auth/me", headers=_auth(old_token)).status_code == 401
    me = client.get("/api/auth/me", headers=_auth(new_token))
    assert me.status_code == 200
    assert me.json()["email"] == EMAIL

    login = client.post(
        "/api/auth/login",
        json={"email": EMAIL, "password": NEW_PASSWORD},
    )
    assert login.status_code == 200


def test_create_all_backfills_missing_user_columns(tmp_path: Path) -> None:
    db_path = tmp_path / "legacy.db"
    connection = sqlite3.connect(db_path)
    try:
        connection.execute(
            "CREATE TABLE users ("
            "id VARCHAR(36) PRIMARY KEY, "
            "email VARCHAR(320) NOT NULL UNIQUE, "
            "password_hash VARCHAR(512) NOT NULL, "
            "role VARCHAR(16) NOT NULL, "
            "created_at DATETIME NOT NULL)"
        )
        connection.execute(
            "INSERT INTO users (id, email, password_hash, role, created_at) "
            "VALUES ('u1', 'legacy@example.com', 'hash', 'member', "
            "'2026-01-01 00:00:00')"
        )
        connection.commit()
    finally:
        connection.close()

    database = Database(f"sqlite:///{db_path.as_posix()}")
    try:
        database.create_all()
        columns = {column["name"] for column in inspect(database.engine).get_columns("users")}
        assert {"token_version", "preferred_llm_provider"} <= columns

        # Existing rows receive the column default instead of NULL.
        with database.engine.connect() as conn:
            row = conn.execute(
                text(
                    "SELECT token_version, preferred_llm_provider "
                    "FROM users WHERE id = 'u1'"
                )
            ).one()
        assert row[0] == 0
        assert row[1] is None

        # Running startup twice must be a harmless no-op.
        database.create_all()
        again = {column["name"] for column in inspect(database.engine).get_columns("users")}
        assert again == columns
    finally:
        database.dispose()
