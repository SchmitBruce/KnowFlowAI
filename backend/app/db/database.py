"""SQLAlchemy engine, session factory and FastAPI dependency.

Tables are created lazily on first use so tests can point the app at a
temporary SQLite file without touching the developer database.
"""

from __future__ import annotations

from collections.abc import Iterator
from functools import lru_cache
from typing import Any

from sqlalchemy import Engine, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

# Idempotent column backfills for databases created before a column was added.
# ``create_all`` only creates missing tables, never alters existing ones, so
# these ``ALTER TABLE ... ADD COLUMN`` statements run at startup. Keep the DDL
# portable across SQLite and PostgreSQL and reuse this map for later tickets.
_SCHEMA_COLUMNS: dict[str, tuple[tuple[str, str], ...]] = {
    "users": (
        ("token_version", "INTEGER NOT NULL DEFAULT 0"),
        ("preferred_llm_provider", "VARCHAR(32)"),
    ),
    "documents": (
        ("category", "VARCHAR(24)"),
        ("tags_json", "TEXT NOT NULL DEFAULT '[]'"),
        ("full_summary", "TEXT"),
        ("key_insights_json", "TEXT"),
        ("summary_updated_at", "TIMESTAMP"),
    ),
    "chat_messages": (
        # T4: the model that produced each assistant reply.
        ("provider_model", "VARCHAR(64)"),
    ),
}

# Portable indexes the model declares. ``create_all`` only builds them for new
# tables, so an upgraded database needs these idempotent statements too.
_SCHEMA_INDEXES: tuple[tuple[str, str], ...] = (
    (
        "documents",
        'CREATE INDEX IF NOT EXISTS "ix_documents_category" ON "documents" (category)',
    ),
)

# T2: carry the legacy single ``summary`` column into ``full_summary`` once, so
# older rows keep showing a saved summary after the metadata upgrade.
_DOCUMENTS_SUMMARY_BACKFILL = (
    "UPDATE documents SET full_summary = summary "
    "WHERE full_summary IS NULL AND summary IS NOT NULL AND TRIM(summary) != ''"
)


class Base(DeclarativeBase):
    """Declarative base for every ORM model."""


def build_engine(url: str) -> Engine:
    connect_args: dict[str, Any] = {}
    if url.startswith("sqlite"):
        connect_args["check_same_thread"] = False
    engine = create_engine(url, connect_args=connect_args, future=True)
    if url.startswith("sqlite"):
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def _enable_sqlite_foreign_keys(dbapi_connection: Any, _connection_record: Any) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def _ensure_schema_columns(engine: Engine) -> None:
    """Add missing columns declared in ``_SCHEMA_COLUMNS`` to existing tables."""
    inspector = inspect(engine)
    existing_tables = set(inspector.get_table_names())
    for table, columns in _SCHEMA_COLUMNS.items():
        if table not in existing_tables:
            continue
        present = {column["name"] for column in inspector.get_columns(table)}
        missing = [(name, ddl) for name, ddl in columns if name not in present]
        if missing:
            with engine.begin() as connection:
                for name, ddl in missing:
                    connection.execute(
                        text(f'ALTER TABLE "{table}" ADD COLUMN "{name}" {ddl}')
                    )
        if table == "documents" and (
            "full_summary" in present or any(name == "full_summary" for name, _ in missing)
        ):
            # Runs on every start; the WHERE clause makes it a no-op afterwards.
            with engine.begin() as connection:
                connection.execute(text(_DOCUMENTS_SUMMARY_BACKFILL))

    for table, statement in _SCHEMA_INDEXES:
        if table in existing_tables:
            with engine.begin() as connection:
                connection.execute(text(statement))


class Database:
    """Own one engine together with its session factory."""

    def __init__(self, url: str) -> None:
        self.url = url
        self.engine = build_engine(url)
        self.session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )

    def create_all(self) -> None:
        import app.db.models  # noqa: F401  # register models on Base.metadata

        Base.metadata.create_all(self.engine)
        _ensure_schema_columns(self.engine)

    def session(self) -> Session:
        return self.session_factory()

    def dispose(self) -> None:
        self.engine.dispose()


@lru_cache
def get_database() -> Database:
    settings = get_settings()
    if settings.database_url is None:
        settings.database_path.parent.mkdir(parents=True, exist_ok=True)
    database = Database(settings.effective_database_url)
    database.create_all()
    return database


def get_db() -> Iterator[Session]:
    session = get_database().session()
    try:
        yield session
    finally:
        session.close()
