"""The background index queue from ADR-005, exercised without HTTP."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from app.db.database import Database
from app.db.models import Document, User
from app.parsers.base import CorruptDocumentError
from app.services.document_processor import IndexResult
from app.services.index_queue import (
    INTERRUPTED_MESSAGE,
    IndexQueue,
    reconcile_interrupted_documents,
)


class RecordingProcessor:
    """Indexer double that can block, so "still queued" is observable."""

    def __init__(self, *, fail_with: Exception | None = None) -> None:
        self.indexed: list[str] = []
        self.deleted: list[str] = []
        self.started = threading.Event()
        self.release = threading.Event()
        self.block = False
        self.fail_with = fail_with

    def index_document(
        self,
        file_path: Path,
        filename: str,
        document_id: str,
        *,
        owner_id: str,
    ) -> IndexResult:
        self.indexed.append(document_id)
        self.started.set()
        if self.block and not self.release.wait(timeout=5):
            raise AssertionError("test never released the index job")
        if self.fail_with is not None:
            raise self.fail_with
        return IndexResult(document_id=document_id, page_count=4, chunk_count=7)

    def delete_document_chunks(self, document_id: str) -> None:
        self.deleted.append(document_id)


class Store:
    """A temporary database holding one ``processing`` document."""

    def __init__(self, database: Database, document_id: str) -> None:
        self.database = database
        self.document_id = document_id

    def read(self, document_id: str | None = None) -> Document:
        session = self.database.session()
        try:
            document = session.get(Document, document_id or self.document_id)
            assert document is not None
            return document
        finally:
            session.close()


@pytest.fixture
def store(tmp_path: Path) -> Iterator[Store]:
    database = Database(f"sqlite:///{(tmp_path / 'queue.db').as_posix()}")
    database.create_all()
    session = database.session()
    user = User(email="owner@example.com", password_hash="not-used", role="member")
    session.add(user)
    session.commit()
    session.refresh(user)
    upload = tmp_path / "policy.pdf"
    upload.write_bytes(b"%PDF-1.7 queue test")
    document = Document(
        owner_id=user.id,
        original_filename="policy.pdf",
        stored_filename="policy.pdf",
        file_path=str(upload),
        status="processing",
    )
    session.add(document)
    session.commit()
    session.refresh(document)
    document_id = document.id
    session.close()
    try:
        yield Store(database, document_id)
    finally:
        database.dispose()


def build_queue(store: Store, processor: RecordingProcessor, **kwargs) -> IndexQueue:
    return IndexQueue(
        max_workers=kwargs.pop("max_workers", 1),
        session_factory=store.database.session,
        processor_factory=lambda: processor,
        **kwargs,
    )


def test_a_job_marks_the_document_ready(store: Store) -> None:
    processor = RecordingProcessor()
    queue = build_queue(store, processor)

    assert queue.submit(store.document_id) is True
    assert queue.wait_for_idle(timeout=10) is True

    document = store.read()
    assert document.status == "ready"
    assert document.page_count == 4
    assert document.chunk_count == 7
    assert document.error_message is None
    assert processor.indexed == [store.document_id]
    queue.shutdown(wait=True)


def test_submitting_the_same_document_twice_runs_it_once(store: Store) -> None:
    processor = RecordingProcessor()
    processor.block = True
    queue = build_queue(store, processor)

    assert queue.submit(store.document_id) is True
    assert processor.started.wait(timeout=5)
    assert queue.submit(store.document_id) is False
    assert queue.is_pending(store.document_id) is True

    processor.release.set()
    assert queue.wait_for_idle(timeout=10) is True
    assert processor.indexed == [store.document_id]
    queue.shutdown(wait=True)


def test_a_parse_failure_lands_on_the_document(store: Store) -> None:
    processor = RecordingProcessor(fail_with=CorruptDocumentError("The PDF is broken."))
    queue = build_queue(store, processor)

    queue.submit(store.document_id)
    assert queue.wait_for_idle(timeout=10) is True

    document = store.read()
    assert document.status == "failed"
    assert "broken" in (document.error_message or "")
    queue.shutdown(wait=True)


def test_a_deleted_document_is_skipped(store: Store) -> None:
    processor = RecordingProcessor()
    queue = build_queue(store, processor)

    queue.submit("missing-document")
    assert queue.wait_for_idle(timeout=10) is True

    assert processor.indexed == []
    queue.shutdown(wait=True)


def test_shutdown_refuses_new_jobs(store: Store) -> None:
    queue = build_queue(store, RecordingProcessor())

    queue.shutdown()

    with pytest.raises(RuntimeError):
        queue.submit(store.document_id)


def test_shutdown_does_not_leave_jobs_pending(store: Store) -> None:
    """Cancelled futures never run ``_run``, so shutdown has to clear the set.

    Otherwise ``wait_for_idle`` blocks on jobs that no thread will ever start.
    """
    processor = RecordingProcessor()
    processor.block = True
    queue = build_queue(store, processor)

    assert queue.submit(store.document_id) is True
    assert processor.started.wait(timeout=5)
    queue.shutdown()

    assert queue.wait_for_idle(timeout=1) is True
    processor.release.set()



def test_reconcile_marks_interrupted_rows_failed(store: Store) -> None:
    count = reconcile_interrupted_documents(store.database.session)

    assert count == 1
    document = store.read()
    assert document.status == "failed"
    assert document.error_message == INTERRUPTED_MESSAGE
    # A second run is a no-op: the row is no longer pending.
    assert reconcile_interrupted_documents(store.database.session) == 0
