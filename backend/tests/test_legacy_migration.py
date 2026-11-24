"""Tests for the S2/S3 -> S4 SQLite migration (KF-004)."""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from app.db.legacy_migration import USERS_DDL, migrate

OWNER_ID = "11111111-1111-1111-1111-111111111111"
OWNER_EMAIL = "owner@example.com"

LEGACY_SCHEMA = """
CREATE TABLE documents (
    id VARCHAR(36) NOT NULL,
    original_filename VARCHAR(512) NOT NULL,
    stored_filename VARCHAR(512) NOT NULL,
    file_path VARCHAR(1024) NOT NULL,
    file_size_bytes INTEGER NOT NULL,
    page_count INTEGER NOT NULL,
    chunk_count INTEGER NOT NULL,
    status VARCHAR(16) NOT NULL,
    error_message TEXT,
    summary TEXT,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id)
);
CREATE TABLE conversations (
    id VARCHAR(36) NOT NULL,
    document_id VARCHAR(36),
    title VARCHAR(60) NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(document_id) REFERENCES documents (id) ON DELETE CASCADE
);
CREATE TABLE chat_messages (
    id VARCHAR(36) NOT NULL,
    conversation_id VARCHAR(36) NOT NULL,
    role VARCHAR(16) NOT NULL,
    content TEXT NOT NULL,
    sources_json TEXT NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(conversation_id) REFERENCES conversations (id) ON DELETE CASCADE
);
"""

NOW = "2026-11-01 10:00:00"


def _seed_legacy_database(path: Path, *, with_user: bool = True) -> None:
    with sqlite3.connect(path) as conn:
        conn.executescript(LEGACY_SCHEMA)
        conn.execute(USERS_DDL)
        if with_user:
            conn.execute(
                "INSERT INTO users (id, email, password_hash, role, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (OWNER_ID, OWNER_EMAIL, "scrypt$placeholder", "member", NOW),
            )
        conn.execute(
            "INSERT INTO documents (id, original_filename, stored_filename, file_path, "
            "file_size_bytes, page_count, chunk_count, status, error_message, "
            "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "doc-1",
                "report.pdf",
                "uuid.pdf",
                "uploads/uuid.pdf",
                2048,
                2,
                3,
                "ready",
                None,
                NOW,
                NOW,
            ),
        )
        conn.execute(
            "INSERT INTO conversations (id, document_id, title, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?)",
            ("conv-1", "doc-1", "Retention policy", NOW, NOW),
        )
        conn.execute(
            "INSERT INTO chat_messages (id, conversation_id, role, content, "
            "sources_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            ("msg-1", "conv-1", "user", "How long is retention?", "[]", NOW),
        )
        conn.commit()


def _columns(path: Path, table: str) -> set[str]:
    with sqlite3.connect(path) as conn:
        return {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}


def _rows(path: Path, query: str) -> list[tuple[object, ...]]:
    with sqlite3.connect(path) as conn:
        return conn.execute(query).fetchall()


def _write_empty_database(path: Path) -> None:
    sqlite3.connect(path).close()


def test_plan_reports_the_rebuild_without_touching_the_file(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _seed_legacy_database(database)
    before = database.read_bytes()

    report = migrate(database, OWNER_EMAIL)

    assert report.applied is False
    assert any("rebuild documents" in step for step in report.steps)
    assert any("rebuild conversations" in step for step in report.steps)
    assert report.backup_path is None
    assert database.read_bytes() == before
    assert "owner_id" not in _columns(database, "documents")


def test_apply_backfills_the_owner_and_preserves_rows(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _seed_legacy_database(database)

    report = migrate(database, OWNER_EMAIL.upper(), apply=True)

    assert report.applied is True
    assert report.backup_path is not None and report.backup_path.exists()
    assert report.counts_before["documents"] == report.counts_after["documents"] == 1
    assert report.counts_before["conversations"] == report.counts_after["conversations"] == 1
    assert report.counts_before["chat_messages"] == report.counts_after["chat_messages"] == 1
    assert report.warnings == []

    documents = _rows(database, "SELECT id, owner_id FROM documents")
    conversations = _rows(database, "SELECT id, owner_id, title FROM conversations")
    assert documents == [("doc-1", OWNER_ID)]
    assert conversations == [("conv-1", OWNER_ID, "Retention policy")]


def test_migration_keeps_foreign_keys_and_indexes(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _seed_legacy_database(database)

    migrate(database, OWNER_EMAIL, apply=True)

    with sqlite3.connect(database) as conn:
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        indexes = {
            row[0]
            for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")
        }
        conn.execute("PRAGMA foreign_keys = ON")
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO conversations (id, owner_id, document_id, title, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
                ("conv-x", "missing-owner", None, "orphan", NOW, NOW),
            )

    assert "ix_documents_owner_id" in indexes
    assert "ix_conversations_owner_id" in indexes


def test_second_run_is_a_noop(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _seed_legacy_database(database)
    migrate(database, OWNER_EMAIL, apply=True)

    report = migrate(database, OWNER_EMAIL, apply=True)

    assert report.applied is True
    assert report.steps == ["database already matches the S4 schema"]
    assert report.counts_before == report.counts_after
    assert report.warnings == []


def test_unknown_owner_aborts_and_rolls_back(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _seed_legacy_database(database)

    with pytest.raises(ValueError, match="No user with email"):
        migrate(database, "nobody@example.com", apply=True)

    assert "owner_id" not in _columns(database, "documents")
    assert _rows(database, "SELECT COUNT(*) FROM documents") == [(1,)]
    assert _rows(database, "SELECT COUNT(*) FROM conversations") == [(1,)]


def test_missing_legacy_columns_are_filled_and_reported(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    with sqlite3.connect(database) as conn:
        conn.executescript(
            """
            CREATE TABLE documents (
                id VARCHAR(36) NOT NULL,
                original_filename VARCHAR(512) NOT NULL,
                stored_filename VARCHAR(512) NOT NULL,
                file_path VARCHAR(1024) NOT NULL,
                file_size_bytes INTEGER NOT NULL,
                page_count INTEGER NOT NULL,
                chunk_count INTEGER NOT NULL,
                status VARCHAR(16) NOT NULL,
                created_at DATETIME NOT NULL,
                updated_at DATETIME NOT NULL,
                PRIMARY KEY (id)
            );
            """
        )
        conn.execute(USERS_DDL)
        conn.execute(
            "INSERT INTO users (id, email, password_hash, role, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (OWNER_ID, OWNER_EMAIL, "scrypt$placeholder", "member", NOW),
        )
        conn.execute(
            "INSERT INTO documents (id, original_filename, stored_filename, file_path, "
            "file_size_bytes, page_count, chunk_count, status, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            ("doc-1", "report.pdf", "uuid.pdf", "uploads/uuid.pdf", 1, 1, 1, "ready", NOW, NOW),
        )
        conn.commit()

    report = migrate(database, OWNER_EMAIL, apply=True)

    assert any("documents.summary was missing" in warning for warning in report.warnings)
    assert any("documents.error_message was missing" in warning for warning in report.warnings)
    assert _rows(database, "SELECT id, summary, error_message FROM documents") == [
        ("doc-1", None, None)
    ]


def test_missing_database_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        migrate(tmp_path / "absent.db", OWNER_EMAIL)


def test_empty_database_gets_the_full_owner_scoped_schema(tmp_path: Path) -> None:
    database = tmp_path / "empty.db"
    _write_empty_database(database)

    with pytest.raises(ValueError, match="No user with email"):
        migrate(database, OWNER_EMAIL, apply=True)

    # The failed run rolled the created users table back.
    assert _columns(database, "users") == set()
