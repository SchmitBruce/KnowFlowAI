from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        jwt_secret_key="test-secret-with-at-least-thirty-two-characters",
        jwt_expire_minutes=5,
    )


def test_password_hash_is_salted_and_verifiable() -> None:
    first = hash_password("correct-horse-battery-staple")
    second = hash_password("correct-horse-battery-staple")

    assert first != second
    assert "correct-horse-battery-staple" not in first
    assert verify_password(first, "correct-horse-battery-staple")
    assert not verify_password(first, "wrong-password")


def test_access_token_round_trip_and_invalid_token_rejection() -> None:
    settings = _settings()
    token = create_access_token("user-1", settings)

    assert decode_access_token(token, settings) == "user-1"
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(f"{token}broken", settings)


def test_expired_access_token_is_rejected() -> None:
    settings = _settings()
    token = jwt.encode(
        {
            "sub": "user-1",
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        },
        settings.jwt_secret_key_value,
        algorithm="HS256",
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token, settings)
