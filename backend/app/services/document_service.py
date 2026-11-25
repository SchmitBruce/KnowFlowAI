"""Document registry use cases.

The service owns the delete and reindex cascade from ADR-004: vector chunks and
the original file are cleaned before the database row so a partial failure
never leaves a deleted row pointing at orphaned data.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Document
from app.parsers.base import DocumentParseError
from app.services.document_processor import get_document_processor

logger = logging.getLogger(__name__)

GENERIC_INDEX_ERROR = "索引失败，请查看服务端日志了解详情。"
SUPPORTED_FILE_TYPES = ("pdf", "docx", "pptx")


@dataclass(frozen=True)
class DocumentStats:
    """Aggregated knowledge-base counters."""

    total: int = 0
    ready: int = 0
    processing: int = 0
    failed: int = 0
    total_size_bytes: int = 0
    total_pages: int = 0
    total_chunks: int = 0
    by_type: dict[str, int] = field(default_factory=dict)


class DocumentNotFoundError(LookupError):
    """Raised when a document id does not exist."""

    def __init__(self, document_id: str) -> None:
        super().__init__(f"Document '{document_id}' was not found.")
        self.document_id = document_id


class DocumentBusyError(RuntimeError):
    """Raised when a second index job is requested for one document."""

    def __init__(self, document_id: str) -> None:
        super().__init__(f"Document '{document_id}' is already being indexed.")
        self.document_id = document_id


class DocumentService:
    """Create, index, list and delete registry entries."""

    def __init__(self, session: Session, processor: Any | None = None) -> None:
        self.session = session
        self.processor = processor if processor is not None else get_document_processor()

    def create_processing(
        self,
        *,
        owner_id: str,
        original_filename: str,
        stored_filename: str,
        file_path: Path,
        file_size_bytes: int = 0,
    ) -> Document:
        document = Document(
            owner_id=owner_id,
            original_filename=original_filename,
            stored_filename=stored_filename,
            file_path=str(file_path),
            file_size_bytes=file_size_bytes,
            status="processing",
        )
        self.session.add(document)
        self.session.commit()
        self.session.refresh(document)
        return document

    def list_documents(
        self,
        *,
        owner_id: str,
        page: int = 1,
        page_size: int = 20,
        query: str | None = None,
        file_type: str | None = None,
    ) -> tuple[list[Document], int]:
        """Return one page of the owner's documents, newest first.

        ``query`` matches the original filename case-insensitively and
        ``file_type`` narrows the list to one format; both feed the knowledge
        base search, so the count and the page always describe the same filter.
        """
        conditions = [Document.owner_id == owner_id]
        if query and query.strip():
            conditions.append(
                Document.original_filename.icontains(query.strip(), autoescape=True)
            )
        if file_type in SUPPORTED_FILE_TYPES:
            conditions.append(
                func.lower(Document.original_filename).like(f"%.{file_type.lower()}")
            )

        total_statement = select(func.count()).select_from(Document).where(*conditions)
        total = self.session.scalar(total_statement) or 0
        statement = (
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc(), Document.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self.session.scalars(statement)), total

    def document_stats(self, *, owner_id: str) -> DocumentStats:
        """Aggregate the counters the knowledge base header shows.

        One row scan keeps every number consistent with the others; the list of
        filenames is the only extra column and is needed for the per-format
        breakdown, which SQL cannot group by suffix portably.
        """
        rows = self.session.execute(
            select(
                Document.status,
                Document.file_size_bytes,
                Document.page_count,
                Document.chunk_count,
                Document.original_filename,
            ).where(Document.owner_id == owner_id)
        ).all()

        by_type: dict[str, int] = {}
        ready = processing = failed = 0
        total_size = total_pages = total_chunks = 0
        for status, size, pages, chunks, filename in rows:
            if status == "ready":
                ready += 1
            elif status == "processing":
                processing += 1
            elif status == "failed":
                failed += 1
            total_size += size or 0
            total_pages += pages or 0
            total_chunks += chunks or 0
            suffix = Path(filename).suffix.lstrip(".").lower()
            if suffix:
                by_type[suffix] = by_type.get(suffix, 0) + 1

        return DocumentStats(
            total=len(rows),
            ready=ready,
            processing=processing,
            failed=failed,
            total_size_bytes=total_size,
            total_pages=total_pages,
            total_chunks=total_chunks,
            by_type=by_type,
        )

    def get_document(self, document_id: str, *, owner_id: str) -> Document:
        statement = select(Document).where(
            Document.id == document_id,
            Document.owner_id == owner_id,
        )
        document = self.session.scalar(statement)
        if document is None:
            raise DocumentNotFoundError(document_id)
        return document

    def mark_failed(self, document: Document, message: str) -> Document:
        document.status = "failed"
        document.error_message = message
        self.session.commit()
        self.session.refresh(document)
        return document

    def index_document(self, document: Document) -> Document:
        """Run the indexer and persist the outcome on the registry row."""
        document.status = "processing"
        document.error_message = None
        self.session.commit()

        try:
            result = self.processor.index_document(
                Path(document.file_path),
                document.original_filename,
                document.id,
                owner_id=document.owner_id,
            )
        except DocumentParseError as exc:
            self.mark_failed(document, str(exc))
            raise
        except Exception:
            self.mark_failed(document, GENERIC_INDEX_ERROR)
            logger.exception("document indexing failed", extra={"document_id": document.id})
            raise

        if not self._still_exists(document.id):
            # Deleted while the job was running: the chunks were written after
            # the delete cascade, so nothing else will ever remove them. They
            # would surface as citations for a document the user cannot see.
            self.processor.delete_document_chunks(document.id)
            logger.warning(
                "document removed while indexing; dropped its new chunks",
                extra={"document_id": document.id},
            )
            raise DocumentNotFoundError(document.id)

        document.status = "ready"
        document.page_count = result.page_count
        document.chunk_count = result.chunk_count
        document.error_message = None
        self.session.commit()
        self.session.refresh(document)
        return document

    def _still_exists(self, document_id: str) -> bool:
        """Re-read the row so a delete from another session is visible here."""
        return (
            self.session.scalar(select(Document.id).where(Document.id == document_id))
            is not None
        )

    def delete_document(self, document_id: str, *, owner_id: str) -> None:
        document = self.get_document(document_id, owner_id=owner_id)
        if document.status == "processing":
            # Deleting now would race the index job: it writes vectors *after*
            # this method removes them, leaving orphaned chunks behind.
            raise DocumentBusyError(document_id)

        self.processor.delete_document_chunks(document.id)
        try:
            Path(document.file_path).unlink(missing_ok=True)
        except OSError:
            logger.warning(
                "failed to remove document file",
                extra={"document_id": document.id},
            )

        self.session.delete(document)
        self.session.commit()

    def begin_reindex(self, document_id: str, *, owner_id: str) -> Document:
        """Clear chunks and mark the row ``processing`` for a queued reindex.

        The actual indexing happens on the queue (ADR-005); this only does the
        part that must be atomic with the user's request.
        """
        document = self.get_document(document_id, owner_id=owner_id)
        if document.status == "processing":
            raise DocumentBusyError(document_id)

        file_path = Path(document.file_path)
        if not file_path.is_file():
            self.mark_failed(
                document,
                "原始文件已丢失，请重新上传。",
            )
            raise FileNotFoundError(str(file_path))

        self.processor.delete_document_chunks(document.id)
        document.status = "processing"
        document.error_message = None
        self.session.commit()
        self.session.refresh(document)
        return document
