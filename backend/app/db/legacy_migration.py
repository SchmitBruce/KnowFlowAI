"""Rebuild an S2/S3 SQLite database into the S4 owner-scoped schema (KF-004).

The S2/S3 releases created ``documents`` and ``conversations`` without an
``owner_id``. S4 requires that column to be non-null with a foreign key to
``users``, and SQLite cannot add such a constraint in place, so the tables are
rebuilt and the existing rows are assigned to one account.

The default is a dry run: it prints what would change and touches nothing.
``apply=True`` copies the file next to the original first, then rebuilds inside
a single transaction. Re-running on an already migrated database is a no-op.

A user must exist before the migration runs. Start the API once so
``create_all`` creates ``users``, register an account, stop the API, then run::

    python scripts/migrate_s2_s3_database.py --owner-email you@example.com --apply
"""

from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

USERS_TABLE = "users"
OWNER_SCOPED_TABLES = ("documents", "conversations")
MANAGED_TABLES = (*OWNER_SCOPED_TABLES, "chat_messages")

USERS_DDL = """
CREATE TABLE IF NOT EXISTS "users" (
    id VARCHAR(36) NOT NULL,
    email VARCHAR(320) NOT NULL,
    password_hash VARCHAR(512) NOT NULL,
    role VARCHAR(16) NOT NULL,
    created_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    UNIQUE (email)
)
"""

TABLE_DDL = {
    "documents": """
CREATE TABLE "{name}" (
    id VARCHAR(36) NOT NULL,
    owner_id VARCHAR(36) NOT NULL,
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
    PRIMARY KEY (id),
    FOREIGN KEY(owner_id) REFERENCES "users" (id) ON DELETE CASCADE
)
""",
    "conversations": """
CREATE TABLE "{name}" (
    id VARCHAR(36) NOT NULL,
    owner_id VARCHAR(36) NOT NULL,
    document_id VARCHAR(36),
    title VARCHAR(60) NOT NULL,
    created_at DATETIME NOT NULL,
    updated_at DATETIME NOT NULL,
    PRIMARY KEY (id),
    FOREIGN KEY(owner_id) REFERENCES "users" (id) ON DELETE CASCADE,
    FOREIGN KEY(document_id) REFERENCES "documents" (id) ON DELETE CASCADE
)
""",
}

TARGET_COLUMNS = {
    "documents": (
        "id",
        "owner_id",
        "original_filename",
        "stored_filename",
        "file_path",
        "file_size_bytes",
        "page_count",
        "chunk_count",
        "status",
        "error_message",
        "summary",
        "created_at",
        "updated_at",
    ),
    "conversations": (
        "id",
        "owner_id",
        "document_id",
        "title",
        "created_at",
        "updated_at",
    ),
}

COLUMN_DEFAULTS: dict[str, dict[str, object]] = {
    "documents": {
        "original_filename": "unknown",
        "stored_filename": "unknown",
        "file_path": "",
        "file_size_bytes": 0,
        "page_count": 0,
        "chunk_count": 0,
        "status": "ready",
        "error_message": None,
        "summary": None,
    },
    "conversations": {
        "document_id": None,
        "title": "Untitled conversation",
    },
}

INDEXES = {
    "users": ('CREATE INDEX IF NOT EXISTS "ix_users_email" ON "users" (email)',),
    "documents": (
        'CREATE INDEX IF NOT EXISTS "ix_documents_owner_id" ON "documents" (owner_id)',
    ),
    "conversations": (
        'CREATE INDEX IF NOT EXISTS "ix_conversations_owner_id" ON "conversations" (owner_id)',
        'CREATE INDEX IF NOT EXISTS "ix_conversations_document_id" '
        'ON "conversations" (document_id)',
    ),
}


@dataclass
class MigrationReport:
    """Outcome of planning or applying the migration."""

    database: Path
    applied: bool = False
    steps: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counts_before: dict[str, int] = field(default_factory=dict)
    counts_after: dict[str, int] = field(default_factory=dict)
    backup_path: Path | None = None

    @property
    def changed(self) -> bool:
        return any(step.startswith(("create", "rebuild")) for step in self.steps)


def _tables(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {str(row[0]) for row in rows}


def _columns(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    return {str(row[1]) for row in rows}


def _count(conn: sqlite3.Connection, table: str) -> int:
    if table not in _tables(conn):
        return 0
    return int(conn.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])


def _sql_literal(value: object) -> str:
    if value is None:
        return "NULL"
    if isinstance(value, bool):
        return "1" if value else "0"
    if isinstance(value, int | float):
        return str(value)
    return "'" + str(value).replace("'", "''") + "'"


def _plan(conn: sqlite3.Connection) -> list[str]:
    tables = _tables(conn)
    steps: list[str] = []
    if USERS_TABLE not in tables:
        steps.append("create the users table")

    for table in MANAGED_TABLES:
        if table not in tables:
            if table in OWNER_SCOPED_TABLES:
                steps.append(f"create the {table} table with owner_id")
            continue
        if table in OWNER_SCOPED_TABLES and "owner_id" not in _columns(conn, table):
            steps.append(f"rebuild {table} with a non-null owner_id")

    return steps or ["database already matches the S4 schema"]


def _rebuild_table(
    conn: sqlite3.Connection,
    table: str,
    owner_id: str,
    warnings: list[str],
) -> None:
    existing = _columns(conn, table)
    columns = TARGET_COLUMNS[table]
    select_parts: list[str] = []
    for column in columns:
        if column == "owner_id":
            select_parts.append("?")
        elif column in existing:
            select_parts.append(f'"{column}"')
        else:
            default = COLUMN_DEFAULTS[table][column]
            warnings.append(f"{table}.{column} was missing; filled with {default!r}")
            select_parts.append(_sql_literal(default))

    new_table = f"{table}__new"
    conn.execute(f'DROP TABLE IF EXISTS "{new_table}"')
    conn.execute(TABLE_DDL[table].format(name=new_table))
    conn.execute(
        f'INSERT INTO "{new_table}" ({", ".join(columns)}) '
        f'SELECT {", ".join(select_parts)} FROM "{table}"',
        (owner_id,),
    )
    conn.execute(f'DROP TABLE "{table}"')
    conn.execute(f'ALTER TABLE "{new_table}" RENAME TO "{table}"')


def _create_table(conn: sqlite3.Connection, table: str) -> None:
    conn.execute(TABLE_DDL[table].format(name=table))


def _find_user(conn: sqlite3.Connection, email: str) -> str | None:
    row = conn.execute('SELECT id FROM "users" WHERE email = ?', (email,)).fetchone()
    return str(row[0]) if row is not None else None


def migrate(
    database: Path,
    owner_email: str,
    *,
    apply: bool = False,
) -> MigrationReport:
    """Plan or apply the S4 owner-scope migration for one SQLite file."""
    if not database.exists():
        raise FileNotFoundError(f"Database not found: {database}")

    report = MigrationReport(database=database)
    normalized_email = owner_email.strip().lower()
    if not normalized_email:
        raise ValueError("An owner email is required to backfill owner_id.")

    planning_conn = sqlite3.connect(database)
    try:
        report.counts_before = {table: _count(planning_conn, table) for table in MANAGED_TABLES}
        report.steps = _plan(planning_conn)
    finally:
        planning_conn.close()

    if not apply:
        return report

    report.backup_path = database.with_name(
        f"{database.name}.backup-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}"
    )
    shutil.copy2(database, report.backup_path)

    # isolation_level=None keeps DDL inside the explicit transaction below;
    # the default mode would let CREATE/DROP commit on its own.
    conn = sqlite3.connect(database, isolation_level=None)
    try:
        conn.execute("PRAGMA foreign_keys = OFF")
        conn.execute("BEGIN")
        try:
            conn.execute(USERS_DDL)
            for index_sql in INDEXES["users"]:
                conn.execute(index_sql)

            owner_id = _find_user(conn, normalized_email)
            if owner_id is None:
                raise ValueError(
                    f"No user with email '{normalized_email}'. Start the API once and "
                    "register that account before migrating; nothing was changed."
                )

            for table in OWNER_SCOPED_TABLES:
                if table not in _tables(conn):
                    _create_table(conn, table)
                elif "owner_id" not in _columns(conn, table):
                    _rebuild_table(conn, table, owner_id, report.warnings)
                for index_sql in INDEXES.get(table, ()):
                    conn.execute(index_sql)

            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise

        violations = conn.execute("PRAGMA foreign_key_check").fetchall()
        report.warnings.extend(
            f"foreign key violation: {row[0]} row {row[1]} -> {row[2]}"
            for row in violations
        )
        report.counts_after = {table: _count(conn, table) for table in MANAGED_TABLES}
        _verify_owner_scope(conn, report)
    finally:
        conn.close()

    report.applied = True
    return report


def _verify_owner_scope(conn: sqlite3.Connection, report: MigrationReport) -> None:
    for table in OWNER_SCOPED_TABLES:
        if table not in _tables(conn):
            continue
        missing = int(
            conn.execute(
                f'SELECT COUNT(*) FROM "{table}" WHERE owner_id IS NULL OR owner_id = ""'
            ).fetchone()[0]
        )
        if missing:
            report.warnings.append(f"{table} still has {missing} row(s) without owner_id")

    for table in MANAGED_TABLES:
        before = report.counts_before.get(table, 0)
        after = report.counts_after.get(table, 0)
        if table in OWNER_SCOPED_TABLES and before != after:
            report.warnings.append(f"{table} row count changed: {before} -> {after}")
