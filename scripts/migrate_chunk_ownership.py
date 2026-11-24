"""Audit and repair vector chunk ownership (KF-001).

Chunks indexed before the ownership change carry no ``owner_id`` metadata, so
retrieval cannot scope them to a user. This script reports those chunks and can
repair them. It is read-only unless an explicit action flag is passed.

Usage::

    python scripts/migrate_chunk_ownership.py                 # report only
    python scripts/migrate_chunk_ownership.py --backfill      # copy owner_id from the registry
    python scripts/migrate_chunk_ownership.py --delete-orphans  # drop chunks with no registry row

Run ``--delete-orphans`` only after reading the report: those chunks belong to
documents that no longer exist, so nothing can answer for them.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

import chromadb  # noqa: E402
from chromadb.config import Settings as ChromaSettings  # noqa: E402
from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.db.models import Document  # noqa: E402


def _registry_owners(session: Session) -> dict[str, str]:
    rows = session.execute(select(Document.id, Document.owner_id)).all()
    return {str(document_id): str(owner_id) for document_id, owner_id in rows}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--backfill",
        action="store_true",
        help="write owner_id on chunks whose document still exists",
    )
    parser.add_argument(
        "--delete-orphans",
        action="store_true",
        help="delete chunks whose document no longer exists",
    )
    args = parser.parse_args()

    settings = get_settings()
    client = chromadb.PersistentClient(
        path=str(settings.chroma_dir),
        settings=ChromaSettings(anonymized_telemetry=False),
    )
    collection = client.get_or_create_collection(name=settings.chroma_collection)

    stored = collection.get(include=["metadatas"])
    ids: list[str] = list(stored.get("ids") or [])
    metadatas: list[dict[str, Any]] = list(stored.get("metadatas") or [])

    engine = create_engine(settings.effective_database_url)
    with Session(engine) as session:
        owners = _registry_owners(session)
    engine.dispose()

    missing_owner: list[str] = []
    orphan: list[str] = []
    mismatched: list[str] = []
    repairable: list[tuple[str, str, dict[str, Any]]] = []

    for chunk_id, metadata in zip(ids, metadatas, strict=False):
        metadata = metadata or {}
        document_id = str(metadata.get("document_id", ""))
        registered_owner = owners.get(document_id)
        chunk_owner = metadata.get("owner_id")

        if registered_owner is None:
            orphan.append(chunk_id)
            continue
        if chunk_owner is None:
            missing_owner.append(chunk_id)
            repairable.append((chunk_id, registered_owner, metadata))
        elif str(chunk_owner) != registered_owner:
            mismatched.append(chunk_id)
            repairable.append((chunk_id, registered_owner, metadata))

    print(f"collection      : {settings.chroma_collection}")
    print(f"chunks total    : {len(ids)}")
    print(f"missing owner_id: {len(missing_owner)}")
    print(f"owner mismatch  : {len(mismatched)}")
    print(f"orphan chunks   : {len(orphan)}")
    for chunk_id in orphan[:20]:
        print(f"  orphan: {chunk_id}")

    if not (args.backfill or args.delete_orphans):
        print("\nreport only; pass --backfill and/or --delete-orphans to change data")
        return 0

    if args.backfill and repairable:
        collection.update(
            ids=[chunk_id for chunk_id, _, _ in repairable],
            metadatas=[
                {**metadata, "owner_id": owner_id}
                for _, owner_id, metadata in repairable
            ],
        )
        print(f"backfilled {len(repairable)} chunk(s)")

    if args.delete_orphans and orphan:
        collection.delete(ids=orphan)
        print(f"deleted {len(orphan)} orphan chunk(s)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
