"""Registration, login and account settings endpoints."""

from __future__ import annotations

from typing import cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_access_token
from app.db.database import get_db
from app.db.models import User
from app.models.schemas import (
    ChangePasswordRequest,
    LlmProviderName,
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    UpdatePreferencesRequest,
    UserResponse,
)
from app.services.auth_service import (
    AuthService,
    CurrentPasswordIncorrectError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    PasswordUnchangedError,
)

router = APIRouter()

REGISTRATION_CONFLICT = "Email is already registered."
INVALID_CREDENTIALS = "Invalid email or password."
CURRENT_PASSWORD_INCORRECT = "当前密码不正确"
PASSWORD_UNCHANGED = "新密码不能与当前密码相同"


def _client_key(request: Request, action: str) -> str:
    host = request.client.host if request.client is not None else "unknown"
    return f"auth:{action}:{host}"


def _ensure_auth_configured(settings: Settings) -> None:
    if settings.jwt_secret_key is None:
        raise HTTPException(status_code=503, detail="Authentication is not configured.")


def _user_response(user: User) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        role=user.role,
        preferred_llm_provider=cast(
            LlmProviderName | None, user.preferred_llm_provider
        ),
        created_at=user.created_at,
    )


def _token_response(user: User, settings: Settings) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(
            user.id, settings, token_version=user.token_version
        ),
        expires_in=settings.jwt_expire_minutes * 60,
        user=_user_response(user),
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Create a member account and return its initial bearer token."""
    _ensure_auth_configured(settings)
    enforce_rate_limit(
        _client_key(request, "register"),
        limit=settings.auth_rate_limit_per_minute,
    )
    try:
        user = AuthService(db).register(email=payload.email, password=payload.password)
    except EmailAlreadyRegisteredError:
        raise HTTPException(status_code=409, detail=REGISTRATION_CONFLICT) from None
    return _token_response(user, settings)


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Verify credentials and return a bearer token."""
    _ensure_auth_configured(settings)
    enforce_rate_limit(
        _client_key(request, "login"),
        limit=settings.auth_rate_limit_per_minute,
    )
    try:
        user = AuthService(db).authenticate(email=payload.email, password=payload.password)
    except InvalidCredentialsError:
        raise HTTPException(status_code=401, detail=INVALID_CREDENTIALS) from None
    return _token_response(user, settings)


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)) -> UserResponse:
    """Return the current account, re-checking ``token_version`` on the way."""
    return _user_response(user)


@router.patch("/preferences", response_model=UserResponse)
def update_preferences(
    payload: UpdatePreferencesRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UserResponse:
    """Update the default LLM preference; a null value clears it."""
    updated = AuthService(db).update_preferences(
        user=user,
        preferred_llm_provider=payload.preferred_llm_provider,
    )
    return _user_response(updated)


@router.post("/password", response_model=TokenResponse)
def change_password(
    payload: ChangePasswordRequest,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenResponse:
    """Rotate the password and return a fresh token for the current session.

    A wrong current password returns 400 rather than 401 so the client does not
    treat it as an expired session and log the user out.
    """
    _ensure_auth_configured(settings)
    enforce_rate_limit(
        _client_key(request, "password"),
        limit=settings.auth_rate_limit_per_minute,
    )
    try:
        updated = AuthService(db).change_password(
            user=user,
            current_password=payload.current_password,
            new_password=payload.new_password,
        )
    except CurrentPasswordIncorrectError:
        raise HTTPException(status_code=400, detail=CURRENT_PASSWORD_INCORRECT) from None
    except PasswordUnchangedError:
        raise HTTPException(status_code=400, detail=PASSWORD_UNCHANGED) from None
    return _token_response(updated, settings)
