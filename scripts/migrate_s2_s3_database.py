"""Migrate an S2/S3 SQLite database to the S4 owner-scoped schema (KF-004).

S2/S3 stored documents and conversations without an ``owner_id``. S4 requires a
non-null owner with a foreign key, which SQLite cannot add in place, so this
script rebuilds both tables and assigns existing rows to one account.

The default run is read-only. ``--apply`` copies the database first, rebuilds
inside one transaction, then checks foreign keys and row counts.

Usage::

    python scripts/migrate_s2_s3_database.py --owner-email you@example.com
    python scripts/migrate_s2_s3_database.py --owner-email you@example.com --apply

The account must exist already: start the API once so ``create_all`` creates
``users``, register, stop the API, then run with ``--apply``.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.db.legacy_migration import MANAGED_TABLES, migrate  # noqa: E402

SQLITE_PREFIX = "sqlite:///"


def _default_database() -> Path:
    url = get_settings().effective_database_url
    if not url.startswith(SQLITE_PREFIX):
        raise SystemExit("This migration only supports local SQLite databases.")
    return Path(url[len(SQLITE_PREFIX):])


def _print_counts(label: str, counts: dict[str, int]) -> None:
    joined = ", ".join(f"{table}={counts.get(table, 0)}" for table in MANAGED_TABLES)
    print(f"{label}: {joined}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--database",
        type=Path,
        default=None,
        help="SQLite file to migrate (defaults to the configured database)",
    )
    parser.add_argument(
        "--owner-email",
        required=True,
        help="registered account that will own every migrated row",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="write the migration; without it the script only reports",
    )
    args = parser.parse_args()

    database = args.database or _default_database()
    try:
        report = migrate(database, args.owner_email, apply=args.apply)
    except (FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}")
        return 2

    print(f"database: {report.database}")
    for step in report.steps:
        print(f"  - {step}")
    _print_counts("before  ", report.counts_before)
    for warning in report.warnings:
        print(f"warning : {warning}")

    if not report.applied:
        print("\nreport only; pass --apply to migrate (a backup is written first)")
        return 0

    print(f"backup  : {report.backup_path}")
    _print_counts("after   ", report.counts_after)
    print("migration applied")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
