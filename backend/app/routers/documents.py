import logging
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile

from app.core.config import Settings, get_settings
from app.models.schemas import UploadResponse
from app.parsers.base import (
    CorruptDocumentError,
    EmptyDocumentError,
    LegacyFormatError,
    UnsupportedDocumentError,
)
from app.parsers.registry import get_parser_registry
from app.services.document_processor import get_document_processor

router = APIRouter()
logger = logging.getLogger(__name__)

UPLOAD_CHUNK_SIZE = 1024 * 1024
UPLOAD_ERROR_DETAIL = "Unable to process the uploaded document."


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


@router.post("/upload", response_model=UploadResponse)
def upload_document(file: UploadFile = File(...)) -> UploadResponse:
    """Validate, persist, and synchronously index one uploaded document."""
    settings: Settings = get_settings()
    safe_filename = _safe_filename(file.filename)
    _validate_upload_suffix(safe_filename)
    file_ext = Path(safe_filename).suffix.lower()

    settings.upload_dir.mkdir(parents=True, exist_ok=True)
    upload_path = settings.upload_dir / f"{uuid4().hex}{file_ext}"
    try:
        _write_limited_upload(
            file=file,
            target=upload_path,
            max_bytes=settings.max_upload_size_mb * 1024 * 1024,
        )
        processor = get_document_processor()
        document_id = processor.process_document(upload_path, safe_filename)
    except HTTPException:
        _remove_failed_upload(upload_path)
        raise
    except CorruptDocumentError as exc:
        _remove_failed_upload(upload_path)
        logger.warning("upload rejected as corrupt", extra={"upload_filename": safe_filename})
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except EmptyDocumentError as exc:
        _remove_failed_upload(upload_path)
        logger.warning("upload rejected as empty", extra={"upload_filename": safe_filename})
        raise HTTPException(status_code=400, detail=str(exc)) from None
    except Exception:
        _remove_failed_upload(upload_path)
        logger.exception(
            "document processing failed",
            extra={"upload_filename": safe_filename, "path": str(upload_path)},
        )
        raise HTTPException(status_code=500, detail=UPLOAD_ERROR_DETAIL) from None

    return UploadResponse(
        message="Document uploaded and processed successfully",
        document_id=document_id,
        filename=safe_filename,
    )


@router.get("/list")
def list_documents() -> dict[str, object]:
    """Return a placeholder until P1-03 adds a document registry."""
    return {
        "documents": [],
        "message": "Document listing not fully implemented in MVP",
    }
