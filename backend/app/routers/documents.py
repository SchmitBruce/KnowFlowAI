import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.database import get_db
from app.db.models import Document
from app.models.schemas import DocumentListResponse, DocumentResponse, UploadResponse
from app.parsers.base import (
    CorruptDocumentError,
    EmptyDocumentError,
    LegacyFormatError,
    UnsupportedDocumentError,
)
from app.parsers.registry import get_parser_registry
from app.services.document_service import DocumentNotFoundError, DocumentService

router = APIRouter()
logger = logging.getLogger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024
UPLOAD_ERROR_DETAIL = "Unable to process the uploaded document."
REINDEX_ERROR_DETAIL = "Unable to reindex the document."
DOCUMENT_NOT_FOUND_DETAIL = "Document not found."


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


def _write_limited_upload(file: UploadFile, target: Path, max_bytes: int) -> None:
    total_bytes = 0
    with target.open("wb") as buffer:
        while chunk := file.file.read(UPLOAD_CHUNK_SIZE):
            total_bytes += len(chunk)
            if total_bytes > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail="Uploaded file is too large.",
                )
            buffer.write(chunk)


def _remove_failed_upload(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        logger.warning("failed to remove partial upload", extra={"path": str(path)})


def _to_response(document: Document) -> DocumentResponse:
    return DocumentResponse.model_validate(document.to_dict())


@router.post("/upload", response_model=UploadResponse)
def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> UploadResponse:
    """Validate, persist, and index one uploaded document."""
    settings: Settings = get_settings()
    safe_filename = _safe_filename(file.filename)
    _validate_upload_suffix(safe_filename)

    stored_filename = f"{uuid4().hex}{Path(safe_filename).suffix.lower()}"
    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    upload_path = settings.upload_dir / stored_filename

    service = DocumentService(db)
    document = service.create_processing(
        original_filename=safe_filename,
        stored_filename=stored_filename,
        file_path=upload_path,
    )
    try:
        _write_limited_upload(
            file=file,
            target=upload_path,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
        )
        document.file_size_bytes = upload_path.stat().st_size
        db.commit()
        service.index_document(document)
    except HTTPException as exc:
        _remove_failed_upload(upload_path)
        service.mark_failed(document, str(exc.detail))
        raise
    except CorruptDocumentError as exc:
        _remove_failed_upload(upload_path)
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except EmptyDocumentError as exc:
        _remove_failed_upload(upload_path)
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception:
        _remove_failed_upload(upload_path)
        logger.exception(
            "document processing failed",
            extra={"upload_filename": safe_filename, "document_id": document.id},
        )
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL) from None

    return UploadResponse(
        message="Document uploaded and processed successfully",
        document_id=document.id,
        filename=safe_filename,
    )


@router.get("", response_model=DocumentListResponse)
def list_documents(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> DocumentListResponse:
    """Return every registered document, newest first."""
    documents, total = DocumentService(db).list_documents(page=page, page_size=page_size)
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
) -> DocumentListResponse:
    """Backward compatible alias for the pre-registry list endpoint."""
    return list_documents(page=page, page_size=page_size, db=db)


@router.get("/{document_id}", response_model=DocumentResponse)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentResponse:
    try:
        return _to_response(DocumentService(db).get_document(document_id))
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None


@router.delete("/{document_id}", status_code=204)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> Response:
    try:
        DocumentService(db).delete_document(document_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    return Response(status_code=204)


@router.post("/{document_id}/reindex", response_model=DocumentResponse)
def reindex_document(document_id: str, db: Session = Depends(get_db)) -> DocumentResponse:
    service = DocumentService(db)
    try:
        document = service.reindex_document(document_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None
    except FileNotFoundError:
        raise HTTPException(
            status_code=409,
            detail="Original file is missing; upload the document again.",
        ) from None
    except CorruptDocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except EmptyDocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception:
        logger.exception("document reindex failed", extra={"document_id": document_id})
        raise HTTPException(status_code=500, detail=REINDEX_ERROR_DETAIL) from None
    return _to_response(document)
