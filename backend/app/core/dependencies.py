"""Shared FastAPI dependencies for authenticated resources."""

from __future__ import annotations

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import decode_access_token_payload
from app.db.database import get_db
from app.db.models import User

bearer_scheme = HTTPBearer(auto_error=False)
AUTHENTICATION_REQUIRED = "Authentication required."


def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=401,
        detail=AUTHENTICATION_REQUIRED,
        headers={"WWW-Authenticate": "Bearer"},
    )


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> User:
    """Resolve a bearer token to its active local account."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized()
    if settings.jwt_secret_key is None:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")

    try:
        user_id, token_version = decode_access_token_payload(
            credentials.credentials, settings
        )
    except (jwt.InvalidTokenError, RuntimeError):
        raise _unauthorized() from None

    user = db.get(User, user_id)
    if user is None or user.token_version != token_version:
        # A stale ``ver`` means the token was revoked by a password change.
        raise _unauthorized()
    return user
