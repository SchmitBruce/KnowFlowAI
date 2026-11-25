import logging
from dataclasses import dataclass
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.db.database import get_db
from app.db.models import Document, User
from app.models.schemas import DocumentListResponse, DocumentResponse, UploadResponse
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

router = APIRouter()
logger = logging.getLogger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024
UPLOAD_ERROR_DETAIL = "Unable to process the uploaded document."
REINDEX_ERROR_DETAIL = "Unable to reindex the document."
DOCUMENT_NOT_FOUND_DETAIL = "Document not found."
MIME_CONTENT_MISMATCH_DETAIL = "The declared file type does not match the file content."
QUEUE_UNAVAILABLE_DETAIL = "Indexing is unavailable; the server is shutting down."
DOCUMENT_BUSY_DELETE_DETAIL = (
    "This document is still being indexed. Try again in a moment."
)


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
}


def _safe_filename(filename: str | None) -> str:
    if not filename:
        raise HTTPException(status_code=400, detail="A filename is required.")

    normalized = filename.replace("\\", "/")
    safe_name = normalized.rsplit("/", maxsplit=1)[-1].strip()
    if not safe_name or safe_name in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename.")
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
            detail="The declared file type is not allowed for this extension.",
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
                    detail="Uploaded file is too large.",
                )
            if not signature_checked:
                signature_checked = True
                if not chunk.startswith(signature):
                    raise HTTPException(status_code=415, detail=MIME_CONTENT_MISMATCH_DETAIL)
            buffer.write(chunk)
    if not signature_checked:
        raise HTTPException(status_code=400, detail="Uploaded file is empty.")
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
        message="Document accepted for indexing",
        document_id=document.id,
        filename=safe_filename,
        status=document.status,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> DocumentListResponse:
    """Return every registered document, newest first."""
    documents, total = DocumentService(db).list_documents(
        owner_id=current_user.id,
        page=page,
        page_size=page_size,
    )
    return DocumentListResponse(
        documents=[_to_response(document) for document in documents],
        total=total,
        page=page,
        page_size=page_size,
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
            detail="This document is already being indexed.",
        ) from None
    except FileNotFoundError:
        raise HTTPException(
            status_code=409,
            detail="Original file is missing; upload the document again.",
        ) from None
    except Exception:
        logger.exception("document reindex failed", extra={"document_id": document_id})
        raise HTTPException(status_code=500, detail=REINDEX_ERROR_DETAIL) from None

    _enqueue_index(document.id, service, document)
    db.refresh(document)
    return _to_response(document)
