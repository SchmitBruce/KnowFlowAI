"""Password hashing and JWT helpers."""

from __future__ import annotations

import base64
import hashlib
import hmac
import os
from datetime import UTC, datetime, timedelta

import jwt

from app.core.config import Settings

PASSWORD_ALGORITHM = "scrypt"
PASSWORD_SALT_BYTES = 16
PASSWORD_HASH_BYTES = 64
JWT_ALGORITHM = "HS256"


def _encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).decode("ascii")


def _decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value.encode("ascii"))


def hash_password(password: str) -> str:
    salt = os.urandom(PASSWORD_SALT_BYTES)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=2**14,
        r=8,
        p=1,
        dklen=PASSWORD_HASH_BYTES,
    )
    return f"{PASSWORD_ALGORITHM}${_encode(salt)}${_encode(digest)}"


def verify_password(password_hash: str, password: str) -> bool:
    try:
        algorithm, encoded_salt, encoded_digest = password_hash.split("$", 2)
        if algorithm != PASSWORD_ALGORITHM:
            return False
        salt = _decode(encoded_salt)
        expected = _decode(encoded_digest)
        actual = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**14,
            r=8,
            p=1,
            dklen=len(expected),
        )
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(actual, expected)


def create_access_token(
    user_id: str, settings: Settings, *, token_version: int = 0
) -> str:
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": user_id,
            # ``ver`` is compared against ``users.token_version`` on every
            # request, so a password change can revoke all older tokens.
            "ver": token_version,
            "iat": now,
            "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
        },
        settings.jwt_secret_key_value,
        algorithm=JWT_ALGORITHM,
    )


def decode_access_token_payload(token: str, settings: Settings) -> tuple[str, int]:
    """Return ``(subject, token_version)`` from a verified bearer token.

    Tokens issued before ``ver`` existed decode as version ``0`` so in-flight
    sessions keep working until the account password changes.
    """
    payload = jwt.decode(
        token,
        settings.jwt_secret_key_value,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "exp"]},
    )
    subject = payload.get("sub")
    if not isinstance(subject, str) or not subject:
        raise jwt.InvalidTokenError("Token subject is missing.")
    version = payload.get("ver", 0)
    # bool is a subclass of int; reject it explicitly so True is not read as 1.
    if isinstance(version, bool) or not isinstance(version, int):
        raise jwt.InvalidTokenError("Token version is invalid.")
    return subject, version


def decode_access_token(token: str, settings: Settings) -> str:
    subject, _ = decode_access_token_payload(token, settings)
    return subject
