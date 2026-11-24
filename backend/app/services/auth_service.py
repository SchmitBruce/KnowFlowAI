"""Authentication use cases backed by the local user table."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import hash_password, verify_password
from app.db.models import User

INVALID_CREDENTIALS_MESSAGE = "Invalid email or password."
_DUMMY_PASSWORD_HASH = hash_password("knowflow-dummy-password-not-used")


class EmailAlreadyRegisteredError(ValueError):
    """Raised when registration cannot create a unique account."""


class InvalidCredentialsError(ValueError):
    """Raised when an email and password pair cannot be authenticated."""


def normalize_email(email: str) -> str:
    return email.strip().lower()


class AuthService:
    """Register users and verify credentials without leaking account existence."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def register(self, *, email: str, password: str) -> User:
        normalized_email = normalize_email(email)
        existing = self.session.scalar(select(User).where(User.email == normalized_email))
        if existing is not None:
            raise EmailAlreadyRegisteredError(INVALID_CREDENTIALS_MESSAGE)

        user = User(
            email=normalized_email,
            password_hash=hash_password(password),
            role="member",
        )
        self.session.add(user)
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise EmailAlreadyRegisteredError(INVALID_CREDENTIALS_MESSAGE) from None
        self.session.refresh(user)
        return user

    def authenticate(self, *, email: str, password: str) -> User:
        normalized_email = normalize_email(email)
        user = self.session.scalar(select(User).where(User.email == normalized_email))
        password_hash = user.password_hash if user is not None else _DUMMY_PASSWORD_HASH
        if not verify_password(password_hash, password) or user is None:
            raise InvalidCredentialsError(INVALID_CREDENTIALS_MESSAGE)
        return user
