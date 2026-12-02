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


class CurrentPasswordIncorrectError(ValueError):
    """Raised when a password change supplies the wrong current password."""


class PasswordUnchangedError(ValueError):
    """Raised when the requested new password equals the current one."""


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

    def update_preferences(
        self, *, user: User, preferred_llm_provider: str | None
    ) -> User:
        """Persist the account's default LLM preference (``None`` clears it)."""
        user.preferred_llm_provider = preferred_llm_provider
        self.session.commit()
        self.session.refresh(user)
        return user

    def change_password(
        self, *, user: User, current_password: str, new_password: str
    ) -> User:
        """Replace the password and revoke every token issued before now."""
        if not verify_password(user.password_hash, current_password):
            raise CurrentPasswordIncorrectError(INVALID_CREDENTIALS_MESSAGE)
        if verify_password(user.password_hash, new_password):
            raise PasswordUnchangedError(INVALID_CREDENTIALS_MESSAGE)

        user.password_hash = hash_password(new_password)
        # Bumping the version invalidates all outstanding JWTs in one write.
        user.token_version += 1
        self.session.commit()
        self.session.refresh(user)
        return user
