from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]
VALID_LOG_LEVELS = {"CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG"}
# Presets understood by uvicorn; anything else must be a "<module>:<attribute>"
# import string pointing at a zero-argument event loop factory.
VALID_UVICORN_LOOPS = {"auto", "none", "asyncio", "uvloop", "zuvloop"}
# Providers the RAG service knows how to call. A typo here would silently
# disable answer generation, so unknown names are rejected at boot.
VALID_LLM_PROVIDERS = {"deepseek", "gemini", "openai"}


class Settings(BaseSettings):
    """Environment-backed application settings.

    The backend .env file is resolved from this source file, not from the
    process working directory. Container deployments inject values through
    environment variables instead of baking secrets into the image.
    """

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "KnowFlow AI API"
    app_version: str = "1.0.0"
    environment: Literal["development", "test", "production"] = "development"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1, le=65535)
    log_level: str = "INFO"
    # Windows hosts whose Winsock stack breaks IOCP AcceptEx (WinError 10014)
    # need "asyncio:SelectorEventLoop" here; keep "auto" everywhere else.
    uvicorn_loop: str = "auto"
    uvicorn_reload: bool = False
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    cors_allow_credentials: bool = True

    google_api_key: SecretStr | None = None
    openai_api_key: SecretStr | None = None
    deepseek_api_key: SecretStr | None = None

    jwt_secret_key: SecretStr | None = None
    jwt_expire_minutes: int = Field(default=60, ge=1, le=1440)
    auth_rate_limit_per_minute: int = Field(default=10, ge=1, le=120)
    upload_rate_limit_per_minute: int = Field(default=30, ge=1, le=300)

    gemini_model: str = "gemini-2.0-flash"
    openai_chat_model: str = "gpt-3.5-turbo"
    openai_embedding_model: str = "text-embedding-3-small"
    local_embedding_model: str = "all-MiniLM-L6-v2"
    # DeepSeek exposes an OpenAI-compatible chat API, so it reuses the openai
    # SDK with a different base URL. It has no embeddings endpoint, so setting
    # only DEEPSEEK_API_KEY leaves retrieval on the local/zero-vector path.
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_chat_model: str = "deepseek-chat"
    # Providers are tried left to right; unconfigured ones return nothing and
    # the next one is used. Empty means "always answer offline".
    llm_provider_order: str = "deepseek,gemini,openai"

    upload_dir: Path = BACKEND_DIR / "uploads"
    chroma_dir: Path = BACKEND_DIR / "chroma_db"
    database_path: Path = BACKEND_DIR / "data" / "knowflow.db"
    # Set DATABASE_URL to point at PostgreSQL in production; when empty the
    # local SQLite file above is used.
    database_url: str | None = None
    chroma_collection: str = "documents"
    # ChromaDB phones home to PostHog by default. Document contents are
    # customer data, so telemetry stays off unless explicitly enabled.
    chroma_anonymized_telemetry: bool = False
    fallback_embedding_dim: int = Field(default=384, gt=0)

    chunk_size: int = Field(default=1000, gt=0)
    chunk_overlap: int = Field(default=200, ge=0)
    max_upload_size_mb: int = Field(default=50, gt=0)
    # Concurrent index jobs per process (ADR-005). Keep it small: parsing a PDF
    # holds the GIL in bursts, and the embedding provider rate-limits anyway.
    index_workers: int = Field(default=2, ge=1, le=8)

    retrieval_distance_threshold: float = Field(default=1.5, gt=0)
    default_search_results: int = Field(default=8, gt=0)
    question_search_results: int = Field(default=12, gt=0)
    broad_search_results: int = Field(default=15, gt=0)
    # Documents at or below this chunk count are always analysed in full: every
    # stored chunk enters the context, so the answer covers all pages instead
    # of the retrieval top-k (which silently dropped everything past 8 chunks).
    full_document_chunk_limit: int = Field(default=40, ge=1, le=400)
    # Characters kept per citation snippet (P2-04). Long enough to recognise a
    # passage, short enough that a conversation payload stays small.
    source_snippet_chars: int = Field(default=280, ge=40, le=2000)
    chat_history_limit: int = Field(default=20, ge=2, le=100)
    llm_temperature: float = Field(default=0.7, ge=0, le=2)
    # Quiz generation reads a fixed slice of the knowledge base instead of a
    # semantic search: a quiz should cover the document, not repeat the one
    # passage that happens to match the query.
    quiz_context_chunks: int = Field(default=16, ge=1, le=60)
    quiz_context_chars: int = Field(default=12000, ge=1000, le=60000)
    quiz_temperature: float = Field(default=0.3, ge=0, le=2)
    quiz_rate_limit_per_minute: int = Field(default=10, ge=1, le=120)

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.strip().upper()
        if normalized not in VALID_LOG_LEVELS:
            raise ValueError(f"log_level must be one of {sorted(VALID_LOG_LEVELS)}")
        return normalized

    @field_validator("upload_dir", "chroma_dir", "database_path")
    @classmethod
    def resolve_storage_path(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return (BACKEND_DIR / value).resolve()

    @field_validator("jwt_secret_key")
    @classmethod
    def validate_jwt_secret_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        secret = value.get_secret_value()
        if len(secret) < 32:
            raise ValueError("jwt_secret_key must contain at least 32 characters")
        return value

    @field_validator("uvicorn_loop")
    @classmethod
    def validate_uvicorn_loop(cls, value: str) -> str:
        normalized = value.strip()
        if normalized in VALID_UVICORN_LOOPS:
            return normalized
        module, _, attribute = normalized.partition(":")
        if not module or not attribute or ":" in attribute:
            raise ValueError(
                "uvicorn_loop must be one of "
                f"{sorted(VALID_UVICORN_LOOPS)} or a '<module>:<attribute>' import string"
            )
        return normalized

    @field_validator("llm_provider_order")
    @classmethod
    def validate_llm_provider_order(cls, value: str) -> str:
        names = [name.strip().lower() for name in value.split(",") if name.strip()]
        unknown = [name for name in names if name not in VALID_LLM_PROVIDERS]
        if unknown:
            raise ValueError(
                f"llm_provider_order contains unknown providers {unknown}; "
                f"expected a subset of {sorted(VALID_LLM_PROVIDERS)}"
            )
        # De-duplicate but keep the declared priority order.
        ordered = list(dict.fromkeys(names))
        return ",".join(ordered)

    @model_validator(mode="after")
    def validate_chunking(self) -> "Settings":
        if self.chunk_overlap >= self.chunk_size:
            raise ValueError("chunk_overlap must be smaller than chunk_size")
        if self.cors_allow_credentials and "*" in self.cors_origin_list:
            raise ValueError(
                "cors_origins cannot contain '*' when credentials are enabled"
            )
        # Fail at boot instead of serving 503 from every protected endpoint.
        if self.environment == "production" and self.jwt_secret_key is None:
            raise ValueError(
                "JWT_SECRET_KEY is required when ENVIRONMENT=production. "
                'Generate one with: python -c "import secrets; '
                'print(secrets.token_urlsafe(48))"'
            )
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def effective_database_url(self) -> str:
        """Return the SQLAlchemy URL, defaulting to the local SQLite file."""
        if self.database_url:
            return self.database_url
        return f"sqlite:///{self.database_path.as_posix()}"

    @property
    def google_api_key_value(self) -> str | None:
        return self.google_api_key.get_secret_value() if self.google_api_key else None

    @property
    def jwt_secret_key_value(self) -> str:
        if self.jwt_secret_key is None:
            raise RuntimeError("JWT secret is not configured.")
        return self.jwt_secret_key.get_secret_value()

    @property
    def openai_api_key_value(self) -> str | None:
        return self.openai_api_key.get_secret_value() if self.openai_api_key else None

    @property
    def deepseek_api_key_value(self) -> str | None:
        return (
            self.deepseek_api_key.get_secret_value() if self.deepseek_api_key else None
        )

    @property
    def llm_provider_order_list(self) -> list[str]:
        return [name for name in self.llm_provider_order.split(",") if name]


@lru_cache
def get_settings() -> Settings:
    return Settings()
