import logging

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.core.rate_limit import enforce_rate_limit
from app.db.database import get_db
from app.db.models import User
from app.models.schemas import (
    QuizAttemptPatchRequest,
    QuizAttemptResponse,
    QuizAttemptSubmitRequest,
    QuizGenerateRequest,
    QuizGenerateResponse,
    QuizListResponse,
    QuizStatsResponse,
)
from app.services.quiz_service import (
    ACTIVE_ATTEMPT_EXISTS,
    QUIZ_ATTEMPT_NOT_FOUND,
    QUIZ_DOCUMENT_NOT_FOUND,
    QUIZ_DOCUMENT_NOT_READY,
    QUIZ_NOT_FOUND,
    QUIZ_PROVIDER_UNAVAILABLE,
    ActiveAttemptExistsError,
    AttemptStateError,
    QuizAttemptNotFoundError,
    QuizDocumentNotFoundError,
    QuizDocumentNotReadyError,
    QuizGenerationError,
    QuizNotFoundError,
    QuizService,
    QuizSourceError,
)
from app.services.rag_service import ProviderGenerationError, ProviderUnavailableError

router = APIRouter()
logger = logging.getLogger(__name__)

MODEL_GENERATION_FAILED = "模型调用失败，请稍后重试。"


def get_quiz_service(db: Session = Depends(get_db)) -> QuizService:
    return QuizService(db)


def _translate_common_errors(exc: Exception) -> HTTPException:
    if isinstance(exc, QuizDocumentNotFoundError):
        return HTTPException(status_code=404, detail=QUIZ_DOCUMENT_NOT_FOUND)
    if isinstance(exc, QuizNotFoundError):
        return HTTPException(status_code=404, detail=QUIZ_NOT_FOUND)
    if isinstance(exc, QuizAttemptNotFoundError):
        return HTTPException(status_code=404, detail=QUIZ_ATTEMPT_NOT_FOUND)
    if isinstance(exc, QuizDocumentNotReadyError):
        return HTTPException(status_code=409, detail=QUIZ_DOCUMENT_NOT_READY)
    if isinstance(exc, QuizSourceError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ActiveAttemptExistsError):
        return HTTPException(
            status_code=409,
            detail={
                "message": ACTIVE_ATTEMPT_EXISTS,
                "active_attempt": exc.active_attempt,
            },
        )
    if isinstance(exc, AttemptStateError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ProviderUnavailableError):
        return HTTPException(status_code=409, detail=QUIZ_PROVIDER_UNAVAILABLE)
    if isinstance(exc, ProviderGenerationError):
        return HTTPException(status_code=502, detail=MODEL_GENERATION_FAILED)
    if isinstance(exc, QuizGenerationError):
        return HTTPException(status_code=502, detail=str(exc))
    raise exc


@router.post("/generate", response_model=QuizGenerateResponse)
def generate_quiz(
    payload: QuizGenerateRequest,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizGenerateResponse:
    """Generate a persistent quiz and open its first in-progress attempt."""
    settings = get_settings()
    enforce_rate_limit(f"quiz:{current_user.id}", limit=settings.quiz_rate_limit_per_minute)
    try:
        return service.generate(owner_id=current_user.id, request=payload)
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.get("", response_model=QuizListResponse)
def list_quizzes(
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizListResponse:
    """List quiz history with each quiz's completed attempt summaries."""
    return service.list_quizzes(owner_id=current_user.id)


@router.get("/stats", response_model=QuizStatsResponse)
def quiz_stats(
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizStatsResponse:
    """Return the real learning dashboard counters."""
    return service.stats(owner_id=current_user.id)


@router.get("/attempts/active", response_model=QuizAttemptResponse | None)
def active_attempt(
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse | None:
    """Resume the current attempt, settling an expired one as timed out."""
    return service.get_active_attempt(owner_id=current_user.id)


@router.get("/attempts/{attempt_id}", response_model=QuizAttemptResponse)
def get_attempt(
    attempt_id: str,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse:
    """Read one attempt; in-progress and abandoned attempts hide answers."""
    try:
        return service.get_attempt(owner_id=current_user.id, attempt_id=attempt_id)
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.patch("/attempts/{attempt_id}", response_model=QuizAttemptResponse)
def patch_attempt(
    attempt_id: str,
    payload: QuizAttemptPatchRequest,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse:
    """Sync draft answers, navigation and elapsed active seconds."""
    try:
        return service.patch_attempt(
            owner_id=current_user.id,
            attempt_id=attempt_id,
            request=payload,
        )
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.post("/attempts/{attempt_id}/submit", response_model=QuizAttemptResponse)
def submit_attempt(
    attempt_id: str,
    payload: QuizAttemptSubmitRequest,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse:
    """Grade the whole attempt and return the full review payload."""
    try:
        return service.submit_attempt(
            owner_id=current_user.id,
            attempt_id=attempt_id,
            request=payload,
        )
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.post("/attempts/{attempt_id}/abandon", response_model=QuizAttemptResponse)
def abandon_attempt(
    attempt_id: str,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse:
    """Abandon an active attempt without counting it in statistics."""
    try:
        return service.abandon_attempt(
            owner_id=current_user.id, attempt_id=attempt_id
        )
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.post("/{quiz_id}/attempts", response_model=QuizAttemptResponse)
def create_attempt(
    quiz_id: str,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> QuizAttemptResponse:
    """Start a retake, subject to the one-active-attempt rule."""
    try:
        return service.create_attempt(owner_id=current_user.id, quiz_id=quiz_id)
    except Exception as exc:
        raise _translate_common_errors(exc) from None


@router.delete("/{quiz_id}", status_code=204)
def delete_quiz(
    quiz_id: str,
    service: QuizService = Depends(get_quiz_service),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Delete one quiz and cascade its attempts."""
    try:
        service.delete_quiz(owner_id=current_user.id, quiz_id=quiz_id)
    except Exception as exc:
        raise _translate_common_errors(exc) from None
    return Response(status_code=204)
