"""Document registry use cases.

The service owns the delete and reindex cascade from ADR-004: vector chunks and
the original file are cleaned before the database row so a partial failure
never leaves a deleted row pointing at orphaned data.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.db.models import Document, parse_tags_json, utc_now
from app.models.schemas import KeyInsightItem
from app.parsers.base import DocumentParseError
from app.services.document_processor import get_document_processor

logger = logging.getLogger(__name__)

GENERIC_INDEX_ERROR = "索引失败，请查看服务端日志了解详情。"
SUPPORTED_FILE_TYPES = ("pdf", "docx", "pptx")

CATEGORY_MAX_LENGTH = 24
TAG_MAX_LENGTH = 24
MAX_TAGS_PER_DOCUMENT = 10
# Sentinel used by the list endpoint to mean "documents with no category".
UNCATEGORIZED = "__uncategorized__"


def normalize_category(value: str | None) -> str | None:
    """Trim a category name; whitespace-only becomes ``None`` (未分类)."""
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    if len(cleaned) > CATEGORY_MAX_LENGTH:
        raise ValueError(f"分类名称不能超过 {CATEGORY_MAX_LENGTH} 个字符。")
    return cleaned


def normalize_tags(tags: Iterable[str] | None) -> list[str]:
    """Trim tags, drop blanks, de-duplicate case-insensitively (keep first casing)."""
    if tags is None:
        return []
    normalized: list[str] = []
    seen: set[str] = set()
    for raw in tags:
        tag = (raw or "").strip()
        if not tag:
            continue
        if len(tag) > TAG_MAX_LENGTH:
            raise ValueError(f"单个标签不能超过 {TAG_MAX_LENGTH} 个字符。")
        key = tag.casefold()
        if key in seen:
            continue
        seen.add(key)
        normalized.append(tag)
    if len(normalized) > MAX_TAGS_PER_DOCUMENT:
        raise ValueError(f"单文档最多 {MAX_TAGS_PER_DOCUMENT} 个标签。")
    return normalized


def _document_has_tags(document: Document, wanted: set[str]) -> bool:
    """Multi-tag filter is an AND over case-insensitive tag names."""
    present = {tag.casefold() for tag in parse_tags_json(document.tags_json)}
    return wanted.issubset(present)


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
    summarized: int = 0
    categories: list[tuple[str, int]] = field(default_factory=list)
    tags: list[tuple[str, int]] = field(default_factory=list)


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
        category: str | None = None,
        uncategorized: bool = False,
        tags: list[str] | None = None,
        status: str | None = None,
        has_summary: bool | None = None,
    ) -> tuple[list[Document], int]:
        """Return one page of the owner's documents, newest first.

        Every supplied filter is combined with AND. ``query`` matches the
        filename, category, tags and saved summary/insights case-insensitively.
        Tag filtering runs in Python because ``tags_json`` is an opaque text
        column; it is an AND over every selected tag (case-insensitive).
        """
        conditions = [Document.owner_id == owner_id]
        if query and query.strip():
            term = query.strip()
            conditions.append(
                or_(
                    Document.original_filename.icontains(term, autoescape=True),
                    Document.category.icontains(term, autoescape=True),
                    Document.tags_json.icontains(term, autoescape=True),
                    Document.full_summary.icontains(term, autoescape=True),
                    Document.key_insights_json.icontains(term, autoescape=True),
                )
            )
        if file_type in SUPPORTED_FILE_TYPES:
            conditions.append(
                func.lower(Document.original_filename).like(f"%.{file_type.lower()}")
            )
        if uncategorized or category == UNCATEGORIZED:
            conditions.append(Document.category.is_(None))
        elif category is not None:
            normalized_category = normalize_category(category)
            if normalized_category is not None:
                conditions.append(Document.category == normalized_category)
        if status is not None:
            conditions.append(Document.status == status)
        if has_summary is True:
            conditions.append(
                and_(
                    Document.full_summary.is_not(None),
                    func.trim(Document.full_summary) != "",
                )
            )
        elif has_summary is False:
            conditions.append(
                or_(
                    Document.full_summary.is_(None),
                    func.trim(Document.full_summary) == "",
                )
            )

        wanted_tags = {tag.casefold() for tag in normalize_tags(tags)}
        ordered = (
            select(Document)
            .where(*conditions)
            .order_by(Document.created_at.desc(), Document.id.desc())
        )
        if wanted_tags:
            # Pagination after filtering keeps the total consistent with the page.
            filtered = [
                document
                for document in self.session.scalars(ordered)
                if _document_has_tags(document, wanted_tags)
            ]
            total = len(filtered)
            start = (page - 1) * page_size
            return filtered[start : start + page_size], total

        total_statement = select(func.count()).select_from(Document).where(*conditions)
        total = self.session.scalar(total_statement) or 0
        statement = ordered.offset((page - 1) * page_size).limit(page_size)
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
                Document.category,
                Document.tags_json,
                Document.full_summary,
            ).where(Document.owner_id == owner_id)
        ).all()

        by_type: dict[str, int] = {}
        category_counts: dict[str, int] = {}
        # key -> (display name, count); case-insensitive grouping keeps first casing.
        tag_counts: dict[str, tuple[str, int]] = {}
        ready = processing = failed = summarized = 0
        total_size = total_pages = total_chunks = 0
        for status, size, pages, chunks, filename, category, tags_json, full_summary in rows:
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
            if category:
                category_counts[category] = category_counts.get(category, 0) + 1
            if full_summary and full_summary.strip():
                summarized += 1
            for tag in parse_tags_json(tags_json):
                key = tag.casefold()
                display, count = tag_counts.get(key, (tag, 0))
                tag_counts[key] = (display, count + 1)

        categories = sorted(
            category_counts.items(), key=lambda item: (-item[1], item[0].casefold())
        )
        tags = sorted(
            tag_counts.values(), key=lambda item: (-item[1], item[0].casefold())
        )

        return DocumentStats(
            total=len(rows),
            ready=ready,
            processing=processing,
            failed=failed,
            total_size_bytes=total_size,
            total_pages=total_pages,
            total_chunks=total_chunks,
            by_type=by_type,
            summarized=summarized,
            categories=categories,
            tags=tags,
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

    def update_metadata(
        self,
        owner_id: str,
        document_id: str,
        *,
        category: str | None = None,
        tags: list[str] | None = None,
        set_category: bool | None = None,
        set_tags: bool | None = None,
    ) -> Document:
        """Update category/tags; a field is written only when the caller sent it.

        ``set_category``/``set_tags`` are tri-state: ``None`` infers intent from
        whether a value was supplied, so direct service calls write both while
        the router can still clear a field by sending an explicit empty value.
        """
        document = self.get_document(document_id, owner_id=owner_id)
        write_category = set_category if set_category is not None else category is not None
        write_tags = set_tags if set_tags is not None else tags is not None
        if write_category:
            document.category = normalize_category(category)
        if write_tags:
            document.tags_json = json.dumps(normalize_tags(tags), ensure_ascii=False)
        if write_category or write_tags:
            document.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(document)
        return document

    def save_summary(
        self,
        owner_id: str,
        document_id: str,
        *,
        full_summary: str,
        key_insights: Iterable[KeyInsightItem | dict[str, Any]],
    ) -> Document:
        """Persist a generated summary and its insights for one document.

        Page references are checked against the registered page count so a
        stale or fabricated page cannot be saved; documents without pagination
        (``page_count == 0``) accept ``None`` pages. Insights may arrive as
        validated models or plain ``{"text", "page"}`` dicts.
        """
        document = self.get_document(document_id, owner_id=owner_id)
        insights: list[dict[str, Any]] = []
        for item in key_insights:
            if isinstance(item, dict):
                text = str(item.get("text") or "").strip()
                page = item.get("page")
            else:
                text = item.text.strip()
                page = item.page
            normalized_page = (
                page if isinstance(page, int) and not isinstance(page, bool) else None
            )
            if page is not None and normalized_page is None:
                raise ValueError("页码必须为正整数。")
            if (
                normalized_page is not None
                and document.page_count > 0
                and not (1 <= normalized_page <= document.page_count)
            ):
                raise ValueError(f"页码必须在 1 到 {document.page_count} 之间。")
            insights.append({"text": text, "page": normalized_page})

        document.full_summary = full_summary
        document.key_insights_json = json.dumps(insights, ensure_ascii=False)
        document.summary_updated_at = utc_now()
        document.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(document)
        return document

    def delete_summary(self, owner_id: str, document_id: str) -> Document:
        """Clear the saved summary while keeping the document and its chunks."""
        document = self.get_document(document_id, owner_id=owner_id)
        document.full_summary = None
        document.key_insights_json = None
        document.summary_updated_at = None
        document.updated_at = utc_now()
        self.session.commit()
        self.session.refresh(document)
        return document

    def rename_category(self, owner_id: str, *, old_name: str, new_name: str) -> int:
        """Rename one category for every owned document, merging on collision."""
        old_category = normalize_category(old_name)
        new_category = normalize_category(new_name)
        if old_category is None or new_category is None:
            raise ValueError("分类名称不能为空。")
        result = self.session.execute(
            update(Document)
            .where(Document.owner_id == owner_id, Document.category == old_category)
            .values(category=new_category, updated_at=utc_now())
        )
        self.session.commit()
        # DML returns a CursorResult at runtime; the generic Result stub omits it.
        return int(cast(Any, result).rowcount or 0)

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
