"""Unit rules for multi-type grading and deterministic offline generation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import MagicMock

from app.core.config import Settings
from app.services.document_processor import RetrievedChunk
from app.services.quiz_service import QuizService, _score_question


def _chunk(
    text: str,
    *,
    document_id: str = "doc-1",
    filename: str = "handbook.pdf",
    page: int | None = 1,
    chunk_index: int = 0,
) -> RetrievedChunk:
    metadata: dict[str, object] = {
        "document_id": document_id,
        "owner_id": "owner-1",
        "filename": filename,
        "chunk_index": chunk_index,
    }
    if page is not None:
        metadata["page_number"] = page
    return RetrievedChunk(text=text, metadata=metadata)


class StubProcessor:
    def __init__(self, chunks: list[RetrievedChunk]) -> None:
        self.chunks = chunks
        self.requests: list[tuple[str, str | None, int]] = []

    def list_chunks(
        self, *, owner_id: str, document_id: str | None = None, limit: int = 10
    ) -> list[RetrievedChunk]:
        self.requests.append((owner_id, document_id, limit))
        return self.chunks[:limit]


def _service(
    chunks: list[RetrievedChunk] | None = None,
    *,
    settings: Settings | None = None,
) -> tuple[QuizService, StubProcessor]:
    processor = StubProcessor(chunks or [])
    service = QuizService(
        MagicMock(),
        settings=settings or Settings(_env_file=None),
        processor=processor,
        rag=MagicMock(),
    )
    return service, processor


def test_single_choice_and_true_false_are_all_or_nothing() -> None:
    assert _score_question("single_choice", [0], [0]) == (1.0, "correct")
    assert _score_question("single_choice", [0], [1]) == (0.0, "wrong")
    assert _score_question("true_false", [1], []) == (0.0, "wrong")


def test_multiple_choice_supports_partial_credit() -> None:
    assert _score_question("multiple_choice", [0, 2], [0, 2]) == (1.0, "correct")
    assert _score_question("multiple_choice", [0, 2], [0]) == (0.5, "partial")
    assert _score_question("multiple_choice", [0, 2], [0, 1]) == (0.0, "wrong")
    assert _score_question("multiple_choice", [0, 2], []) == (0.0, "wrong")


def test_question_coercion_infers_the_type_and_validates_indices() -> None:
    service, _ = _service()
    chunk = _chunk("留存期为七年。", page=2)

    inferred = service._coerce_question(
        {
            "question": "哪些说法正确？",
            "options": ["甲", "乙", "丙", "丁"],
            "answer_indices": [0, 2],
            "explanation": "依据原文。",
            "source_index": 1,
        },
        [chunk],
        ["single_choice", "multiple_choice"],
    )
    assert inferred is not None
    assert inferred.type == "multiple_choice"
    assert inferred.answer_indices == [0, 2]
    assert inferred.citation is not None
    assert inferred.citation.page == 2

    assert (
        service._coerce_question(
            {
                "question": "下标越界",
                "options": ["甲", "乙"],
                "answer_indices": [5],
            },
            [chunk],
            ["single_choice"],
        )
        is None
    )
    assert (
        service._coerce_question(
            {
                "question": "类型未被请求",
                "options": ["甲", "乙"],
                "answer_indices": [0, 1],
                "type": "multiple_choice",
            },
            [chunk],
            ["single_choice"],
        )
        is None
    )


def test_offline_fallback_covers_all_requested_question_types() -> None:
    service, _ = _service()
    chunks = [
        _chunk(
            "数据留存期为七年，到期后会自动删除。审计日志写入审计平台。"
            "系统每三十天自动巡检一次并生成报告。",
            chunk_index=0,
        )
    ]

    questions = service._build_fallback_questions(
        chunks,
        count=3,
        allowed_types=["single_choice", "multiple_choice", "true_false"],
    )

    assert len(questions) == 3
    assert [question.type for question in questions] == [
        "single_choice",
        "multiple_choice",
        "true_false",
    ]
    assert all(question.answer_indices for question in questions)


def test_offline_fallback_honours_a_single_requested_type() -> None:
    service, _ = _service()
    chunks = [
        _chunk(
            "数据留存期为七年，到期后会自动删除。审计日志写入审计平台。"
            "系统每三十天自动巡检一次并生成报告。"
        )
    ]

    questions = service._build_fallback_questions(
        chunks,
        count=3,
        allowed_types=["true_false"],
    )

    assert questions
    assert {question.type for question in questions} == {"true_false"}


def test_collect_context_spreads_across_a_long_document() -> None:
    chunks = [
        _chunk(f"第 {index} 段的内容足够长，可以参与出题。", chunk_index=index)
        for index in range(120)
    ]
    service, processor = _service(chunks)

    selected = service.collect_context(owner_id="owner-1", document_id="doc-1")

    assert len(selected) == service.settings.quiz_context_chunks
    indexes = [chunk.metadata["chunk_index"] for chunk in selected]
    assert max(indexes) > 60, "the tail of the document must be eligible"
    assert processor.requests[0][2] >= 120


def test_collect_context_interleaves_documents() -> None:
    chunks = [
        _chunk(
            f"文档甲第 {index} 段内容，用于出题。",
            document_id="doc-a",
            chunk_index=index,
        )
        for index in range(10)
    ] + [
        _chunk(
            f"文档乙第 {index} 段内容，用于出题。",
            document_id="doc-b",
            filename="other.docx",
            chunk_index=index,
        )
        for index in range(10)
    ]
    service, _ = _service(chunks)

    selected = service.collect_context(owner_id="owner-1")

    documents = {chunk.metadata["document_id"] for chunk in selected}
    assert documents == {"doc-a", "doc-b"}


def test_duration_is_the_minimum_of_active_physical_and_question_budget() -> None:
    service, _ = _service()
    now = datetime(2026, 12, 2, 12, 0, tzinfo=UTC)
    attempt = SimpleNamespace(
        started_at=now - timedelta(seconds=100),
        duration_seconds=10_000,
    )
    quiz = SimpleNamespace(question_count=3)

    assert (
        service._effective_duration(
            attempt, quiz, active_seconds=50, now=now
        )
        == 50
    )
    assert (
        service._effective_duration(
            attempt, quiz, active_seconds=10_000, now=now
        )
        == 100
    )
    long_attempt = SimpleNamespace(
        started_at=now - timedelta(hours=10),
        duration_seconds=10_000,
    )
    assert (
        service._effective_duration(
            long_attempt, quiz, active_seconds=10_000, now=now
        )
        == 900
    )


def test_answers_are_normalized_to_question_count_and_option_range() -> None:
    service, _ = _service()
    questions = [
        {"options": ["甲", "乙"]},
        {"options": ["A", "B", "C", "D"]},
    ]

    answers = service._normalize_answers([[1, 9], ["0"]], questions)

    assert answers == [[1], []]
