import logging
from collections.abc import AsyncIterator
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from starlette.concurrency import iterate_in_threadpool

from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.db.database import get_db
from app.db.models import Document, User
from app.models.schemas import (
    CategoryCount,
    CategoryRenameRequest,
    CategoryRenameResponse,
    DocumentListResponse,
    DocumentPreviewPage,
    DocumentPreviewResponse,
    DocumentResponse,
    DocumentStatsResponse,
    DocumentSummarySaveRequest,
    DocumentSummaryStreamRequest,
    DocumentUpdateRequest,
    TagCount,
    UploadResponse,
)
from app.parsers.base import (
    DocumentParseError,
    LegacyFormatError,
    UnsupportedDocumentError,
)
from app.parsers.registry import get_parser_registry
from app.services import index_queue
from app.services.document_service import (
    DocumentBusyError,
    DocumentNotFoundError,
    DocumentService,
)
from app.services.rag_service import ProviderUnavailableError
from app.services.summary_service import summary_service

router = APIRouter()
logger = logging.getLogger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024
UPLOAD_ERROR_DETAIL = "文件处理失败，请重试。"
REINDEX_ERROR_DETAIL = "重建索引失败，请稍后重试。"
DOCUMENT_NOT_FOUND_DETAIL = "未找到该文档。"
MIME_CONTENT_MISMATCH_DETAIL = "文件类型与文件内容不一致。"
QUEUE_UNAVAILABLE_DETAIL = "索引服务暂不可用，服务器正在关闭。"
DOCUMENT_BUSY_DELETE_DETAIL = "该文档仍在索引中，请稍后再试。"
DOCUMENT_PREVIEW_NOT_READY_DETAIL = "文档尚未完成索引，暂时无法预览。"
DOCUMENT_SUMMARY_NOT_READY_DETAIL = "文档尚未完成索引，暂时无法生成总结。"
DOCUMENT_SUMMARY_PROVIDER_DETAIL = "该模型未配置密钥，无法使用。"
DOCUMENT_FILE_MISSING_DETAIL = "原始文件已丢失，请重新上传。"
UPLOAD_ACCEPTED_MESSAGE = "文档已接收，正在后台建立索引。"
# A preview is a reading aid, not a download: cap the payload so opening a
# 300-page PDF does not ship megabytes to the browser. ``mode=reader`` opts out
# of the cap and of blank-page skipping so the returned pages line up with the
# real page numbers.
PREVIEW_MAX_CHARS = 20_000
# Suffixes the parser registry resolves to a previewable document type. The
# parser has already accepted the file, so the lookup cannot miss.
PREVIEW_FILE_TYPES: dict[str, Literal["pdf", "docx", "pptx"]] = {
    ".pdf": "pdf",
    ".docx": "docx",
    ".pptx": "pptx",
}


@dataclass(frozen=True)
class UploadFormat:
    """What a browser may declare for a suffix, and what the bytes must be."""

    content_types: frozenset[str]
    signature: bytes


# One entry per suffix the parser registry accepts. Keeping the media type and
# the magic bytes together means a new format cannot be half-registered.
UPLOAD_FORMATS: dict[str, UploadFormat] = {
    ".pdf": UploadFormat(
        content_types=frozenset({"application/pdf", "application/x-pdf"}),
        signature=b"%PDF-",
    ),
    ".docx": UploadFormat(
        content_types=frozenset(
            {"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
        ),
        signature=b"PK\x03\x04",
    ),
    ".pptx": UploadFormat(
        content_types=frozenset(
            {"application/vnd.openxmlformats-officedocument.presentationml.presentation"}
        ),
        signature=b"PK\x03\x04",
    ),
}


def _safe_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="缺少文件名。")

    normalized = filename.replace("\\", "/")
    safe_name = normalized.rsplit("/", maxsplit=1)[-1].strip()
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="文件名不合法。")
    return safe_name


def _validate_upload_suffix(filename: str) -> None:
    """Reject unsupported formats before anything is written to disk."""
    registry = get_parser_registry()
    try:
        registry.resolve(filename)
    except LegacyFormatError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from None
    except UnsupportedDocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None


def _validate_upload_media_type(filename: str, content_type: str | None) -> None:
    suffix = Path(filename).suffix.lower()
    normalized_type = (content_type or "").split(";", maxsplit=1)[0].strip().lower()
    # A suffix the registry can read but that has no declared content type is a
    # configuration gap, not a server error: reject the upload, do not 500.
    upload_format = UPLOAD_FORMATS.get(suffix)
    if upload_format is None or normalized_type not in upload_format.content_types:
        raise HTTPException(
            status_code=415,
            detail="该扩展名不允许此文件类型。",
        )


def _write_limited_upload(
    file: UploadFile,
    target: Path,
    max_bytes: int,
    signature: bytes,
) -> int:
    total_bytes = 0
    signature_checked = False
    with target.open("wb") as buffer:
        while chunk := file.file.read(UPLOAD_CHUNK_SIZE):
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="文件超过大小限制。",
                )
            if not signature_checked:
                signature_checked = True
                if not chunk.startswith(signature):
                    raise HTTPException(status_code=415, detail=MIME_CONTENT_MISMATCH_DETAIL)
            buffer.write(chunk)
    if not signature_checked:
        raise HTTPException(status_code=400, detail="上传的文件为空。")
    return total_bytes


def _remove_failed_upload(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("failed to remove partial upload", extra={"path": str(path)})


def _to_response(document: Document) -> DocumentResponse:
    return DocumentResponse.model_validate(document.to_dict())


def _enqueue_index(document_id: str, service: DocumentService, document: Document) -> None:
    """Hand the document to the index queue, keeping the row truthful.

    In tests the queue is drained inline, so parse failures surface here. The
    row is already marked ``failed`` by ``DocumentService.index_document``; the
    upload still answers 202 because production would only learn about it
    through the status endpoint (ADR-005).
    """
    try:
        index_queue.submit_index_job(document_id)
    except DocumentParseError:
        return
    except RuntimeError:
        service.mark_failed(document, QUEUE_UNAVAILABLE_DETAIL)
        raise HTTPException(status_code=503, detail=QUEUE_UNAVAILABLE_DETAIL) from None


@router.post("/upload", response_model=UploadResponse, status_code=202)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UploadResponse:
    """Validate, persist, and queue one uploaded document for indexing."""
    settings: Settings = get_settings()
    enforce_rate_limit(
        f"upload:{current_user.id}",
        limit=settings.upload_rate_limit_per_minute,
    )
    safe_filename = _safe_filename(file.filename)
    _validate_upload_suffix(safe_filename)
    _validate_upload_media_type(safe_filename, file.content_type)
    suffix = Path(safe_filename).suffix.lower()
    upload_format = UPLOAD_FORMATS[suffix]

    stored_filename = f"{uuid4().hex}{suffix}"
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    upload_path = settings.upload_dir / stored_filename

    service = DocumentService(db)
    document = service.create_processing(
        owner_id=current_user.id,
        original_filename=safe_filename,
        stored_filename=stored_filename,
        file_path=upload_path,
    )
    try:
        file_size_bytes = _write_limited_upload(
            file=file,
            target=upload_path,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
            signature=upload_format.signature,
        )
        document.file_size_bytes = file_size_bytes
        db.commit()
    except HTTPException as exc:
        _remove_failed_upload(upload_path)
        service.mark_failed(document, str(exc.detail))
        raise
    except Exception:
        _remove_failed_upload(upload_path)
        logger.exception(
            "storing the upload failed",
            extra={"upload_filename": safe_filename, "document_id": document.id},
        )
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL) from None

    _enqueue_index(document.id, service, document)
    db.refresh(document)
    return UploadResponse(
        message=UPLOAD_ACCEPTED_MESSAGE,
        document_id=document.id,
        filename=safe_filename,
        status=document.status,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    q: str | None = Query(default=None, max_length=200),
    file_type: Literal["pdf", "docx", "pptx"] | None = None,
    category: str | None = Query(default=None, max_length=24),
    uncategorized: bool = False,
    tags: list[str] | None = Query(default=None),
    status: Literal["ready", "processing", "failed"] | None = None,
    has_summary: bool | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    """Return the owner's documents, newest first, optionally filtered."""
    try:
        documents, total = DocumentService(db).list_documents(
            owner_id=current_user.id,
            page=page,
            page_size=page_size,
            query=q,
            file_type=file_type,
            category=category,
            uncategorized=uncategorized,
            tags=tags,
            status=status,
            has_summary=has_summary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return DocumentListResponse(
        documents=[_to_response(document) for document in documents],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/stats", response_model=DocumentStatsResponse)
def document_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentStatsResponse:
    """Return the knowledge base counters shown above the document table."""
    stats = DocumentService(db).document_stats(owner_id=current_user.id)
    return DocumentStatsResponse(
        total=stats.total,
        ready=stats.ready,
        processing=stats.processing,
        failed=stats.failed,
        total_size_bytes=stats.total_size_bytes,
        total_pages=stats.total_pages,
        total_chunks=stats.total_chunks,
        by_type=stats.by_type,
        summarized=stats.summarized,
        categories=[CategoryCount(name=name, count=count) for name, count in stats.categories],
        tags=[TagCount(name=name, count=count) for name, count in stats.tags],
    )


@router.get("/list", response_model=DocumentListResponse, deprecated=True)
def list_documents_legacy(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    """Backward compatible alias for the pre-registry list endpoint."""
    return list_documents(
        page=page,
        page_size=page_size,
        q=None,
        file_type=None,
        category=None,
        uncategorized=False,
        tags=None,
        status=None,
        has_summary=None,
        db=db,
        current_user=current_user,
    )


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    try:
        document = DocumentService(db).get_document(document_id, owner_id=current_user.id)
        return _to_response(document)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None


@router.patch("/{document_id}", response_model=DocumentResponse)
def update_document_metadata(
    document_id: str,
    payload: DocumentUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Update the editable category/tags of one document.

    Only fields present in the body are written, so a PATCH that changes tags
    does not silently clear the category.
    """
    provided = payload.model_fields_set
    try:
        document = DocumentService(db).update_metadata(
            current_user.id,
            document_id,
            category=payload.category,
            tags=payload.tags,
            set_category="category" in provided,
            set_tags="tags" in provided,
        )
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return _to_response(document)


@router.post("/categories/rename", response_model=CategoryRenameResponse)
def rename_category(
    payload: CategoryRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CategoryRenameResponse:
    """Rename a category across the owner's documents, merging duplicates."""
    try:
        updated_count = DocumentService(db).rename_category(
            current_user.id,
            old_name=payload.old_name,
            new_name=payload.new_name,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return CategoryRenameResponse(updated_count=updated_count)


@router.get("/{document_id}/file")
def get_document_file(
    document_id: str,
    download: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FileResponse:
    """Stream the stored original file with native Range/ETag support.

    Allowed for any index status: the bytes are the user's own upload, and
    ``nosniff`` plus an explicit inline/attachment disposition make the browser
    treat them as a download target, not a same-origin page.
    """
    try:
        document = DocumentService(db).get_document(document_id, owner_id=current_user.id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None

    path = Path(document.file_path)
    if not path.is_file():
        raise HTTPException(status_code=409, detail=DOCUMENT_FILE_MISSING_DETAIL)

    return FileResponse(
        path,
        filename=document.original_filename,
        content_disposition_type="attachment" if download else "inline",
        headers={"X-Content-Type-Options": "nosniff"},
    )


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
def preview_document(
    document_id: str,
    mode: Literal["preview", "reader"] = Query(default="preview"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentPreviewResponse:
    """Return the extracted text of one document.

    ``mode=preview`` (the default) is the original reading aid: the first pages
    only, capped at ``PREVIEW_MAX_CHARS``, blank pages skipped.
    ``mode=reader`` returns every page with blanks preserved so the consumer can
    index pages by their real page number.

    The parser runs on demand instead of being cached: a preview is an explicit
    user action, and the file on disk is the same one the indexer read, so the
    preview can never disagree with the indexed content.
    """
    try:
        document = DocumentService(db).get_document(document_id, owner_id=current_user.id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None

    if document.status != "ready":
        raise HTTPException(status_code=409, detail=DOCUMENT_PREVIEW_NOT_READY_DETAIL)

    path = Path(document.file_path)
    if not path.is_file():
        raise HTTPException(status_code=409, detail=DOCUMENT_FILE_MISSING_DETAIL)

    try:
        parser = get_parser_registry().resolve(document.original_filename)
        parsed = parser.parse(path)
    except DocumentParseError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        logger.exception("document preview failed", extra={"document_id": document.id})
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL) from None

    file_type = PREVIEW_FILE_TYPES[Path(document.original_filename).suffix.lower()]

    if mode == "reader":
        # Every page, blanks included: the reader addresses pages 1..page_count
        # and a skipped blank page would shift every later page number.
        pages = [
            DocumentPreviewPage(page_number=page.page_number, text=page.text)
            for page in parsed.pages
        ]
        truncated = False
    else:
        pages = []
        remaining = PREVIEW_MAX_CHARS
        truncated = False
        for page in parsed.pages:
            if not page.text.strip():
                continue
            if remaining <= 0:
                truncated = True
                break
            text = page.text
            if len(text) > remaining:
                text = f"{text[:remaining].rstrip()}…"
                truncated = True
            pages.append(DocumentPreviewPage(page_number=page.page_number, text=text))
            remaining -= len(text)

    return DocumentPreviewResponse(
        document_id=document.id,
        filename=document.original_filename,
        file_type=file_type,
        page_count=parsed.page_count,
        pages=pages,
        truncated=truncated,
        has_page_numbers=parsed.has_page_numbers,
    )


async def _summary_event_stream(
    *,
    owner_id: str,
    document_id: str,
    provider: str | None,
    page_count: int | None,
) -> AsyncIterator[str]:
    """Render the summary service's frames as SSE lines.

    The service iterator does blocking vector and model work, so each step runs
    in the threadpool; the generator is closed in ``finally`` to release a
    provider stream on client disconnect.
    """
    events = summary_service.stream_events(
        owner_id=owner_id,
        document_id=document_id,
        provider=provider,
        page_count=page_count,
    )
    try:
        async for event in iterate_in_threadpool(events):
            yield event.to_sse()
    finally:
        close = getattr(events, "close", None)
        if close is not None:
            try:
                close()
            except (RuntimeError, ValueError):  # pragma: no cover - worker owns it
                logger.debug("summary stream was still running during close")


@router.post(
    "/{document_id}/summary/stream",
    responses={200: {"content": {"text/event-stream": {}}}},
    response_class=StreamingResponse,
)
async def stream_document_summary(
    document_id: str,
    payload: DocumentSummaryStreamRequest | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Stream a summary and key insights for one indexed document (T5).

    Zero write side effects: the client saves a draft through
    ``PUT /{document_id}/summary``. Only ``status == "ready"`` documents can be
    summarised; an explicitly requested provider without a key is a 409 before
    the stream starts.
    """
    try:
        document = DocumentService(db).get_document(document_id, owner_id=current_user.id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None

    if document.status != "ready":
        raise HTTPException(status_code=409, detail=DOCUMENT_SUMMARY_NOT_READY_DETAIL)

    provider = payload.provider if payload is not None else None
    try:
        summary_service.provider_model_for(provider)
    except ProviderUnavailableError:
        raise HTTPException(
            status_code=409,
            detail=DOCUMENT_SUMMARY_PROVIDER_DETAIL,
        ) from None

    return StreamingResponse(
        _summary_event_stream(
            owner_id=current_user.id,
            document_id=document.id,
            provider=provider,
            page_count=document.page_count,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.put("/{document_id}/summary", response_model=DocumentResponse)
def save_document_summary(
    document_id: str,
    payload: DocumentSummarySaveRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Overwrite the saved summary and insights, refreshing the timestamp."""
    try:
        document = DocumentService(db).save_summary(
            current_user.id,
            document_id,
            full_summary=payload.full_summary,
            key_insights=payload.key_insights,
        )
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    return _to_response(document)


@router.delete("/{document_id}/summary", response_model=DocumentResponse)
def delete_document_summary(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Clear the saved summary without deleting the document or its chunks."""
    try:
        document = DocumentService(db).delete_summary(current_user.id, document_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    return _to_response(document)


@router.delete("/{document_id}", status_code=204)
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    try:
        DocumentService(db).delete_document(document_id, owner_id=current_user.id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    except DocumentBusyError:
        raise HTTPException(status_code=409, detail=DOCUMENT_BUSY_DELETE_DETAIL) from None
    return Response(status_code=204)


@router.post("/{document_id}/reindex", response_model=DocumentResponse, status_code=202)
def reindex_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentResponse:
    """Queue a rebuild of one document's chunks."""
    service = DocumentService(db)
    try:
        document = service.begin_reindex(document_id, owner_id=current_user.id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    except DocumentBusyError:
        raise HTTPException(
            status_code=409,
            detail="该文档正在索引中。",
        ) from None
    except FileNotFoundError:
        raise HTTPException(
            status_code=409,
            detail=DOCUMENT_FILE_MISSING_DETAIL,
        ) from None
    except Exception:
        logger.exception("document reindex failed", extra={"document_id": document_id})
        raise HTTPException(status_code=500, detail=REINDEX_ERROR_DETAIL) from None

    _enqueue_index(document.id, service, document)
    db.refresh(document)
    return _to_response(document)
