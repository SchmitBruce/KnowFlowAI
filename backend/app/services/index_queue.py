"""Process-local queue for document indexing.

The decision and its trade-offs live in
``docs/adr/ADR-005-background-indexing.md``. Short version: uploads enqueue a
document id and return 202, a small thread pool does the parsing/embedding, and
the ``documents`` row is the job record (``processing`` -> ``ready``/``failed``).
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Document
from app.services.document_service import DocumentService

logger = logging.getLogger(__name__)

INTERRUPTED_MESSAGE = (
    "Indexing was interrupted by a server restart. Use Reindex to try again."
)

SessionFactory = Callable[[], Session]


def _default_session_factory() -> Session:
    # Imported lazily: importing the module at import time would create the
    # developer database as a side effect of importing the router.
    from app.db.database import get_database

    return get_database().session()


def _default_processor() -> Any:
    from app.services.document_processor import get_document_processor

    return get_document_processor()


class IndexQueue:
    """Run index jobs on a bounded pool, one job per document at a time."""

    def __init__(
        self,
        *,
        max_workers: int = 2,
        session_factory: SessionFactory | None = None,
        processor_factory: Callable[[], Any] | None = None,
    ) -> None:
        self._session_factory = session_factory or _default_session_factory
        self._processor_factory = processor_factory or _default_processor
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers,
            thread_name_prefix="indexer",
        )
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)
        self._pending: set[str] = set()
        self._closed = False

    def submit(self, document_id: str) -> bool:
        """Queue one document. Returns False when it is already queued.

        Raises ``RuntimeError`` after ``shutdown``; the caller should mark the
        document failed instead of letting it sit at ``processing`` forever.
        """
        with self._lock:
            if self._closed:
                raise RuntimeError("The index queue is shut down.")
            if document_id in self._pending:
                return False
            self._pending.add(document_id)
            try:
                self._executor.submit(self._run, document_id)
            except RuntimeError:
                self._pending.discard(document_id)
                raise
            return True

    def is_pending(self, document_id: str) -> bool:
        with self._lock:
            return document_id in self._pending

    def wait_for_idle(self, timeout: float | None = 30.0) -> bool:
        """Block until the queue drains. Used by tests and shutdown paths."""
        with self._idle:
            return self._idle.wait_for(lambda: not self._pending, timeout=timeout)

    def shutdown(self, *, wait: bool = False) -> None:
        with self._idle:
            self._closed = True
            # Queued futures are cancelled below, so ``_run`` never reaches its
            # own cleanup: clear the bookkeeping here or ``wait_for_idle`` would
            # wait on jobs that will never run.
            self._pending.clear()
            self._idle.notify_all()
        self._executor.shutdown(wait=wait, cancel_futures=True)

    def _run(self, document_id: str) -> None:
        try:
            session = self._session_factory()
            try:
                document = session.get(Document, document_id)
                if document is None:
                    # Deleted while queued: nothing to do, and nothing to report.
                    logger.info(
                        "index job skipped for a removed document",
                        extra={"document_id": document_id},
                    )
                    return
                DocumentService(session, self._processor_factory()).index_document(document)
            finally:
                session.close()
        except Exception:
            # index_document already marked the row failed and logged the trace.
            logger.exception("index job failed", extra={"document_id": document_id})
        finally:
            with self._idle:
                self._pending.discard(document_id)
                self._idle.notify_all()


_queue: IndexQueue | None = None
_queue_lock = threading.Lock()


def get_index_queue() -> IndexQueue:
    global _queue
    with _queue_lock:
        if _queue is None:
            _queue = IndexQueue(max_workers=get_settings().index_workers)
        return _queue


def reset_index_queue(queue: IndexQueue | None = None) -> None:
    """Replace the process singleton. Tests only."""
    global _queue
    with _queue_lock:
        previous, _queue = _queue, queue
    if previous is not None:
        previous.shutdown()


def submit_index_job(document_id: str) -> bool:
    return get_index_queue().submit(document_id)


def shutdown_index_queue() -> None:
    """Stop accepting jobs and let queued ones finish in the background."""
    global _queue
    with _queue_lock:
        queue, _queue = _queue, None
    if queue is not None:
        queue.shutdown()


def reconcile_interrupted_documents(
    session_factory: SessionFactory | None = None,
) -> int:
    """Mark rows left at ``processing`` by a previous process as failed.

    The queue is in-process, so nothing can be running when this runs at
    startup. Without it a crash would leave the UI polling a document forever.
    """
    factory = session_factory or _default_session_factory
    session = factory()
    try:
        documents = session.scalars(
            select(Document).where(Document.status == "processing")
        ).all()
        for document in documents:
            document.status = "failed"
            document.error_message = INTERRUPTED_MESSAGE
        session.commit()
        if documents:
            logger.warning(
                "reconciled documents interrupted by a restart",
                extra={"count": len(documents)},
            )
        return len(documents)
    finally:
        session.close()
