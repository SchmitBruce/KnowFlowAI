import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.db.database import get_db
from app.db.models import User
from app.models.schemas import QuizGenerateRequest, QuizResponse
from app.services.document_service import DocumentNotFoundError, DocumentService
from app.services.quiz_service import quiz_service

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/generate", response_model=QuizResponse)
def generate_quiz(
    payload: QuizGenerateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> QuizResponse:
    """Generate a quiz from one document or the whole knowledge base."""
    settings = get_settings()
    enforce_rate_limit(f"quiz:{current_user.id}", limit=settings.quiz_rate_limit_per_minute)

    if payload.document_id is not None:
        try:
            DocumentService(db).get_document(
                payload.document_id, owner_id=current_user.id
            )
        except DocumentNotFoundError:
            raise HTTPException(status_code=404, detail="未找到该文档。") from None

    try:
        return quiz_service.generate(
            owner_id=current_user.id,
            document_id=payload.document_id,
            count=payload.count,
            difficulty=payload.difficulty,
        )
    except LookupError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None
    except Exception:
        logger.exception(
            "quiz generation failed",
            extra={"document_id": payload.document_id, "owner_id": current_user.id},
        )
        raise HTTPException(status_code=500, detail="出题失败，请稍后重试。") from None
