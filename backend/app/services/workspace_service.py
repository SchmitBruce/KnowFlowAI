"""Aggregate the home dashboard in one read-only session (workspace-v2-spec §4.2).

Counters deliberately reuse the knowledge-base and quiz definitions:

- ``summarized_total`` matches ``DocumentService.document_stats``: a document
  counts once ``full_summary`` is non-blank.
- ``completed_quiz_count`` is the number of quizzes with at least one
  ``completed`` attempt, and ``completed_attempt_count`` counts those attempts.
- ``review_attempts`` keeps only each quiz's latest completed attempt, so a
  full-score retake graduates the quiz out of the mistake list.
"""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Conversation, Document, Quiz, QuizAttempt
from app.models.schemas import (
    DocumentResponse,
    WorkspaceHealthResponse,
    WorkspaceMetricsResponse,
    WorkspaceOverviewResponse,
    WorkspaceReviewAttemptItem,
)

RECENT_DOCUMENT_LIMIT = 5
REVIEW_ATTEMPT_LIMIT = 3


class WorkspaceService:
    """Read the cross-module counters and lists the home page needs."""

    def __init__(self, session: Session) -> None:
        self.session = session

    def overview(self, *, owner_id: str) -> WorkspaceOverviewResponse:
        status_counts = self._document_status_counts(owner_id)
        document_total = sum(status_counts.values())
        ready = status_counts.get("ready", 0)
        processing = status_counts.get("processing", 0)
        failed = status_counts.get("failed", 0)

        summarized_total = self.session.scalar(
            select(func.count(Document.id)).where(
                Document.owner_id == owner_id,
                Document.full_summary.is_not(None),
                func.trim(Document.full_summary) != "",
            )
        ) or 0
        conversation_total = self.session.scalar(
            select(func.count(Conversation.id)).where(
                Conversation.owner_id == owner_id
            )
        ) or 0

        attempt_rows = self._completed_attempt_rows(owner_id)
        review_attempts = self._review_attempts(attempt_rows)

        return WorkspaceOverviewResponse(
            metrics=WorkspaceMetricsResponse(
                document_total=document_total,
                document_ready=ready,
                conversation_total=conversation_total,
                summarized_total=summarized_total,
                completed_quiz_count=len(
                    {attempt.quiz_id for attempt, _ in attempt_rows}
                ),
                completed_attempt_count=len(attempt_rows),
            ),
            health=WorkspaceHealthResponse(
                total=document_total,
                ready=ready,
                processing=processing,
                failed=failed,
                health_percent=(
                    None if document_total == 0 else round(ready / document_total * 100)
                ),
            ),
            recent_documents=self._recent_documents(owner_id),
            review_attempts=review_attempts,
        )

    def _document_status_counts(self, owner_id: str) -> dict[str, int]:
        rows = self.session.execute(
            select(Document.status, func.count(Document.id))
            .where(Document.owner_id == owner_id)
            .group_by(Document.status)
        ).all()
        return {status: count for status, count in rows}

    def _completed_attempt_rows(self, owner_id: str) -> list[tuple[QuizAttempt, str]]:
        """Every completed attempt with its quiz title, newest completion first."""
        rows = self.session.execute(
            select(QuizAttempt, Quiz.title)
            .join(Quiz, Quiz.id == QuizAttempt.quiz_id)
            .where(
                QuizAttempt.owner_id == owner_id,
                QuizAttempt.status == "completed",
            )
            .order_by(QuizAttempt.completed_at.desc(), QuizAttempt.id.desc())
        ).all()
        return [(attempt, title) for attempt, title in rows]

    def _review_attempts(
        self, attempt_rows: list[tuple[QuizAttempt, str]]
    ) -> list[WorkspaceReviewAttemptItem]:
        """Latest completed attempt per quiz, only if it still has mistakes.

        ``attempt_rows`` is already newest-first, so the first occurrence of a
        quiz is its latest completed attempt. A full-score latest attempt is
        skipped, which is how a successful retake graduates the quiz.
        """
        seen_quizzes: set[str] = set()
        review: list[WorkspaceReviewAttemptItem] = []
        for attempt, quiz_title in attempt_rows:
            if attempt.quiz_id in seen_quizzes:
                continue
            seen_quizzes.add(attempt.quiz_id)

            if attempt.completed_at is None:
                continue
            mistake_count = (attempt.wrong_count or 0) + (attempt.partial_count or 0)
            if mistake_count <= 0:
                continue

            review.append(
                WorkspaceReviewAttemptItem(
                    attempt_id=attempt.id,
                    quiz_id=attempt.quiz_id,
                    quiz_title=quiz_title,
                    score_percent=attempt.score_percent or 0,
                    mistake_count=mistake_count,
                    completed_at=attempt.completed_at,
                )
            )
            if len(review) >= REVIEW_ATTEMPT_LIMIT:
                break
        return review

    def _recent_documents(self, owner_id: str) -> list[DocumentResponse]:
        documents = self.session.scalars(
            select(Document)
            .where(Document.owner_id == owner_id)
            .order_by(Document.updated_at.desc(), Document.id.desc())
            .limit(RECENT_DOCUMENT_LIMIT)
        )
        return [
            DocumentResponse.model_validate(document.to_dict())
            for document in documents
        ]
