from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import BACKEND_DIR, Settings


def test_cors_origins_are_normalized() -> None:
    settings = Settings(
        _env_file=None,
        cors_origins="http://localhost:3000, http://127.0.0.1:3000,,",
    )

    assert settings.cors_origin_list == [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]


def test_storage_paths_default_to_backend_directory() -> None:
    settings = Settings(_env_file=None)

    assert settings.upload_dir == BACKEND_DIR / "uploads"
    assert settings.chroma_dir == BACKEND_DIR / "chroma_db"


def test_relative_storage_paths_resolve_against_backend_directory() -> None:
    settings = Settings(_env_file=None, upload_dir=Path("custom_uploads"))

    assert settings.upload_dir == BACKEND_DIR / "custom_uploads"


def test_log_level_is_normalized() -> None:
    settings = Settings(_env_file=None, log_level="debug")

    assert settings.log_level == "DEBUG"


def test_invalid_log_level_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, log_level="verbose")

def test_uvicorn_loop_defaults_to_auto() -> None:
    settings = Settings(_env_file=None)

    assert settings.uvicorn_loop == "auto"
    assert settings.uvicorn_reload is False


def test_uvicorn_loop_accepts_selector_import_string() -> None:
    settings = Settings(_env_file=None, uvicorn_loop=" asyncio:SelectorEventLoop ")

    assert settings.uvicorn_loop == "asyncio:SelectorEventLoop"


def test_invalid_uvicorn_loop_is_rejected() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, uvicorn_loop="SelectorEventLoop")


def test_chunk_overlap_must_be_smaller_than_chunk_size() -> None:
    with pytest.raises(ValidationError):
        Settings(_env_file=None, chunk_size=100, chunk_overlap=100)


def test_secret_values_are_not_plain_strings() -> None:
    settings = Settings(_env_file=None, google_api_key="test-key")

    assert settings.google_api_key is not None
    assert str(settings.google_api_key) == "**********"
    assert settings.google_api_key_value == "test-key"


def test_production_requires_a_jwt_secret() -> None:
    """A production boot without a signing key is a misconfiguration, not a 503."""
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY is required"):
        Settings(_env_file=None, environment="production")


def test_production_accepts_a_configured_jwt_secret() -> None:
    settings = Settings(
        _env_file=None,
        environment="production",
        jwt_secret_key="x" * 40,
    )

    assert settings.jwt_secret_key_value == "x" * 40


def test_development_runs_without_a_jwt_secret() -> None:
    settings = Settings(_env_file=None, environment="development")

    assert settings.jwt_secret_key is None
