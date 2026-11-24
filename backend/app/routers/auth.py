"""Registration and login endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.rate_limit import enforce_rate_limit
from app.core.security import create_access_token
from app.db.database import get_db
from app.db.models import User
from app.models.schemas import LoginRequest, RegisterRequest, TokenResponse, UserResponse
from app.services.auth_service import (
    AuthService,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
)

router = APIRouter()

REGISTRATION_CONFLICT = "Email is already registered."
INVALID_CREDENTIALS = "Invalid email or password."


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
        created_at=user.created_at,
    )


def _token_response(user: User, settings: Settings) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, settings),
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
