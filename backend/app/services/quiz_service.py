"""Persistent quiz generation, taking and grading.

A quiz is a snapshot: ``questions_json`` holds the complete question set
including answers, explanations and citation text, so an attempt can still be
reviewed after the source document is deleted (workspace-v2-spec §3.4-3.5).

Provider handling follows the global invariant: an explicitly requested model
without a configured key raises ``ProviderUnavailableError`` (mapped to 409)
and a failing explicit model never falls back to another provider or to the
offline generator. Only a deployment with no usable model produces the
deterministic multi-type fallback.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.models import Document, Quiz, QuizAttempt, utc_now
from app.models.schemas import (
    QuizAttemptPatchRequest,
    QuizAttemptResponse,
    QuizAttemptSubmitRequest,
    QuizAttemptSummary,
    QuizGenerateRequest,
    QuizGenerateResponse,
    QuizListResponse,
    QuizQuestionCitation,
    QuizQuestionType,
    QuizReviewQuestion,
    QuizSourceType,
    QuizStatsResponse,
    QuizSummaryResponse,
    QuizTakingQuestion,
)
from app.services.document_processor import (
    DocumentProcessor,
    RetrievedChunk,
    get_document_processor,
)
from app.services.rag_service import (
    GenerationResult,
    ProviderGenerationError,
    RAGService,
    rag_service,
)

logger = logging.getLogger(__name__)

QUIZ_SOURCE_EMPTY = "知识库中还没有可用于出题的文档内容，请先上传并完成索引。"
QUIZ_DOCUMENT_EMPTY = "该文档没有可用于出题的内容，请重新索引后再试。"
QUIZ_DOCUMENT_NOT_READY = "该文档尚未完成索引，暂时无法出题。"
QUIZ_DOCUMENT_NOT_FOUND = "未找到该文档。"
QUIZ_NOT_FOUND = "未找到该题卷。"
QUIZ_ATTEMPT_NOT_FOUND = "未找到该作答记录。"
QUIZ_PROVIDER_UNAVAILABLE = "该模型未配置密钥，无法使用。"
QUIZ_GENERATION_FAILED = "未能生成合法题目，请稍后重试。"
QUIZ_MODEL_FAILED = "模型未能返回可用的题目，请稍后重试。"
ACTIVE_ATTEMPT_EXISTS = "已有进行中的作答，请先完成或放弃当前作答。"
ATTEMPT_NOT_ACTIVE = "该作答已结束，无法继续修改。"
ATTEMPT_ABANDONED = "该作答已放弃，无法继续修改。"

CUSTOM_TEXT_EXCERPT_CHARS = 300
MAX_SECONDS_PER_QUESTION = 300
FALLBACK_MESSAGE = "未配置可用的大模型，已根据内容生成确定性多题型题卷。"

DIFFICULTY_LABELS: dict[str, str] = {"easy": "简单", "medium": "中等", "hard": "较难"}
TYPE_LABELS: dict[str, str] = {
    "single_choice": "单选题（恰好 1 个正确选项）",
    "multiple_choice": "多选题（1 个或多个正确选项）",
    "true_false": "判断题（选项固定为 正确/错误）",
}

QUIZ_PROMPT_TEMPLATE = """你是出题助手。请根据给定内容，出 {count} 道{difficulty_label}中文题目。

[可用题型]
{type_lines}

[要求]
1. 每题只使用一种题型，type 必须是上方列出的题型之一。
2. 题目必须能仅凭给定内容判断，不要考察内容之外的知识。
3. 单选题有 4 个互不相同的选项；多选题有 4 个互不相同的选项；
   判断题的 options 固定为 ["正确", "错误"]。
4. answer_indices 是正确选项下标组成的数组，从 0 开始。
5. explanation 用 1-2 句话说明答案依据。
6. 只输出 JSON 对象，不要 Markdown 代码块，不要任何解释文字。

JSON 结构（questions 恰好 {count} 个元素）：
{{"questions": [
  {{"type": "single_choice", "question": "…",
    "options": ["…", "…", "…", "…"], "answer_indices": [0],
    "explanation": "…", "source_index": 1}},
  {{"type": "multiple_choice", "question": "…",
    "options": ["…", "…", "…", "…"], "answer_indices": [0, 2],
    "explanation": "…", "source_index": 1}},
  {{"type": "true_false", "question": "…",
    "options": ["正确", "错误"], "answer_indices": [0],
    "explanation": "…", "source_index": 1}}
]}}

source_index 是该题依据的片段编号（从 1 开始）。

[内容片段]
{context}
[结束]

请直接输出 JSON。"""

SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")
TERM_PATTERNS = (
    re.compile(r"[0-9一二三四五六七八九十百千万零]+(?:\.\d+)?(?:%|天|日|年|月|个|人|次|小时|分钟|元|页)?"),
    re.compile(r"[\u4e00-\u9fff]{3,10}"),
)
SENTENCE_MIN_CHARS = 10
DISTRACTOR_MUTATIONS = "项务制度处理记录模板成本"


class QuizSourceError(LookupError):
    """The selected source has no quiz-able content (409)."""


class QuizDocumentNotFoundError(LookupError):
    """The document does not exist for this owner (404)."""


class QuizDocumentNotReadyError(RuntimeError):
    """The document is still processing or failed (409)."""


class QuizNotFoundError(LookupError):
    """The quiz does not exist for this owner (404)."""


class QuizAttemptNotFoundError(LookupError):
    """The attempt does not exist for this owner (404)."""


class ActiveAttemptExistsError(RuntimeError):
    """The owner already has an unexpired in-progress attempt (409)."""

    def __init__(self, active_attempt: dict[str, Any]) -> None:
        super().__init__(ACTIVE_ATTEMPT_EXISTS)
        self.active_attempt = active_attempt


class AttemptStateError(RuntimeError):
    """The attempt is completed or abandoned and cannot be mutated (409)."""


class QuizGenerationError(RuntimeError):
    """No usable questions could be produced (502)."""


@dataclass(frozen=True)
class GeneratedQuestion:
    type: QuizQuestionType
    question: str
    options: list[str]
    answer_indices: list[int]
    explanation: str
    citation: QuizQuestionCitation | None

    def to_storage(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "question": self.question,
            "options": list(self.options),
            "answer_indices": list(self.answer_indices),
            "explanation": self.explanation,
            "citation": (
                self.citation.model_dump() if self.citation is not None else None
            ),
        }


@dataclass(frozen=True)
class QuizSourceContext:
    source_type: QuizSourceType
    document: Document | None
    label: str
    title: str
    excerpt: str | None
    chunks: list[RetrievedChunk]

    @property
    def source_documents(self) -> list[str]:
        return sorted(
            {
                str(chunk.metadata.get("filename") or "未知文档")
                for chunk in self.chunks
            }
        )


def _as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes even for timezone-aware columns."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _extract_json(raw: str) -> dict[str, Any] | None:
    text = raw.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    start = text.find("{")
    end = text.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        decoded = json.loads(text[start : end + 1])
    except (TypeError, ValueError):
        return None
    return decoded if isinstance(decoded, dict) else None


def _json_list(raw: str | None) -> list[Any]:
    if not raw:
        return []
    try:
        decoded = json.loads(raw)
    except (TypeError, ValueError):
        return []
    return decoded if isinstance(decoded, list) else []


def _snippet(text: str, limit: int = 280) -> str:
    collapsed = " ".join(text.split())
    return collapsed[:limit]


def _location_label(chunk: RetrievedChunk) -> str:
    name = str(chunk.metadata.get("filename") or "未知文档")
    page = chunk.metadata.get("page_number")
    if page is None:
        return f"《{name}》"
    return f"《{name}》第 {page} 页"


def _citation_for(chunk: RetrievedChunk | None) -> QuizQuestionCitation | None:
    if chunk is None:
        return None
    page = chunk.metadata.get("page_number")
    chunk_index = chunk.metadata.get("chunk_index")
    return QuizQuestionCitation(
        document_id=(
            str(chunk.metadata["document_id"])
            if chunk.metadata.get("document_id")
            else None
        ),
        document_name=str(chunk.metadata.get("filename") or "未知文档"),
        page=page if isinstance(page, int) else None,
        chunk_index=chunk_index if isinstance(chunk_index, int) else None,
        text_snippet=_snippet(chunk.text),
    )


def _sentences(text: str) -> list[str]:
    return [
        sentence.strip()
        for sentence in SENTENCE_SPLIT.split(text)
        if sentence and len(sentence.strip()) >= SENTENCE_MIN_CHARS
    ]


def _terms_in(sentence: str) -> list[str]:
    candidates: list[str] = []
    for pattern in TERM_PATTERNS:
        candidates.extend(match.group(0) for match in pattern.finditer(sentence))
    return [term for term in candidates if len(term) >= 2]


def _mutated_variants(answer: str, taken: set[str]) -> list[str]:
    variants: list[str] = []
    for char in DISTRACTOR_MUTATIONS:
        candidate = f"{answer[:-1]}{char}"
        if candidate != answer and candidate not in taken:
            taken.add(candidate)
            variants.append(candidate)
        if len(variants) >= 3:
            break
    return variants


def _pick_answer(terms: list[str]) -> str:
    numeric = [term for term in terms if TERM_PATTERNS[0].fullmatch(term)]
    if numeric:
        return max(numeric, key=len)
    return max(terms, key=len)


def _rotate_options(
    options: list[str], answer_indices: list[int], shift: int
) -> tuple[list[str], list[int]]:
    """Rotate deterministically while keeping answer positions accurate."""
    if not options:
        return options, answer_indices
    shift %= len(options)
    rotated = options[shift:] + options[:shift]
    rotated_answers = sorted((index - shift) % len(options) for index in answer_indices)
    return rotated, rotated_answers


def _infer_type(options: list[str], answer_indices: list[int]) -> QuizQuestionType:
    if len(options) == 2:
        return "true_false"
    if len(answer_indices) > 1:
        return "multiple_choice"
    return "single_choice"


def _score_question(
    question_type: str, correct: list[int], user: list[int]
) -> tuple[float, str]:
    """Return ``(earned_points, verdict)`` for one question.

    A blank answer is graded ``wrong`` rather than a separate "unanswered"
    verdict: the review payload only allows correct/partial/wrong, and the
    dashboard counts it as a miss.
    """
    if not user:
        return 0.0, "wrong"

    correct_set = set(correct)
    user_set = set(user)
    if question_type == "multiple_choice":
        if user_set == correct_set:
            return 1.0, "correct"
        if user_set < correct_set:
            return 0.5, "partial"
        return 0.0, "wrong"
    return (1.0, "correct") if user_set == correct_set else (0.0, "wrong")


def _normalize_indices(value: Any, option_count: int) -> list[int]:
    if not isinstance(value, list):
        return []
    indices: set[int] = set()
    for item in value:
        if isinstance(item, bool):
            continue
        if isinstance(item, int) and 0 <= item < option_count:
            indices.add(item)
    return sorted(indices)


class QuizService:
    """Create quizzes, run timed attempts and compute learning statistics."""

    def __init__(
        self,
        session: Session,
        *,
        settings: Settings | None = None,
        processor: DocumentProcessor | Any | None = None,
        rag: RAGService | Any | None = None,
    ) -> None:
        self.session = session
        self.settings = settings or get_settings()
        self._processor = processor
        self._rag = rag

    @property
    def processor(self) -> Any:
        if self._processor is None:
            self._processor = get_document_processor()
        return self._processor

    @property
    def rag(self) -> Any:
        if self._rag is None:
            self._rag = rag_service
        return self._rag

    # ------------------------------------------------------------------
    # Source selection
    # ------------------------------------------------------------------
    def collect_context(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        ready_document_ids: list[str] | None = None,
    ) -> list[RetrievedChunk]:
        """Return an evenly spread slice of stored chunks.

        When ``ready_document_ids`` is supplied the chunks are read document by
        document so a non-ready file can never enter a knowledge-base quiz.
        """
        budget = self.settings.quiz_context_chunks
        raw: list[RetrievedChunk] = []

        if ready_document_ids:
            per_document = max(1, min(400, (budget * 8) // len(ready_document_ids)))
            for ready_id in ready_document_ids:
                raw.extend(
                    self.processor.list_chunks(
                        owner_id=owner_id,
                        document_id=ready_id,
                        limit=per_document,
                    )
                )
        else:
            raw = self.processor.list_chunks(
                owner_id=owner_id,
                document_id=document_id,
                limit=min(budget * 8, 400),
            )

        groups: dict[str, list[RetrievedChunk]] = {}
        for chunk in raw:
            key = str(chunk.metadata.get("document_id") or "")
            groups.setdefault(key, []).append(chunk)

        selected: list[RetrievedChunk] = []
        per_group = max(1, budget // max(1, len(groups)))
        for group in groups.values():
            if len(group) <= per_group:
                selected.extend(group)
                continue
            stride = len(group) / per_group
            selected.extend(group[int(index * stride)] for index in range(per_group))
        return selected[:budget]

    def _resolve_source(
        self, owner_id: str, request: QuizGenerateRequest
    ) -> QuizSourceContext:
        if request.source_type == "custom_text":
            assert request.custom_text is not None
            text = request.custom_text
            label = "自定义文本"
            title = f"自定义文本 · {_snippet(text, 40)}"
            chunk = RetrievedChunk(
                text=text,
                metadata={"filename": label, "page_number": None},
            )
            return QuizSourceContext(
                source_type="custom_text",
                document=None,
                label=label,
                title=title[:120],
                excerpt=text[:CUSTOM_TEXT_EXCERPT_CHARS],
                chunks=[chunk],
            )

        if request.source_type == "document":
            assert request.document_id is not None
            document = self.session.scalar(
                select(Document).where(
                    Document.id == request.document_id,
                    Document.owner_id == owner_id,
                )
            )
            if document is None:
                raise QuizDocumentNotFoundError(request.document_id)
            if document.status != "ready":
                raise QuizDocumentNotReadyError(document.status)
            chunks = self.collect_context(
                owner_id=owner_id,
                document_id=document.id,
            )
            if not chunks:
                raise QuizSourceError(QUIZ_DOCUMENT_EMPTY)
            return QuizSourceContext(
                source_type="document",
                document=document,
                label=document.original_filename,
                title=document.original_filename[:120],
                excerpt=None,
                chunks=chunks,
            )

        documents = list(
            self.session.scalars(
                select(Document).where(
                    Document.owner_id == owner_id,
                    Document.status == "ready",
                )
            )
        )
        if not documents:
            raise QuizSourceError(QUIZ_SOURCE_EMPTY)
        ready_ids = [document.id for document in documents]
        chunks = self.collect_context(
            owner_id=owner_id,
            ready_document_ids=ready_ids,
        )
        if not chunks:
            raise QuizSourceError(QUIZ_SOURCE_EMPTY)
        label = f"知识库（{len(documents)} 份文档）"
        return QuizSourceContext(
            source_type="knowledge_base",
            document=None,
            label=label,
            title=f"{label} · 综合测验",
            excerpt=None,
            chunks=chunks,
        )

    # ------------------------------------------------------------------
    # Generation
    # ------------------------------------------------------------------
    def _context_text(self, chunks: list[RetrievedChunk]) -> str:
        budget = self.settings.quiz_context_chars
        blocks: list[str] = []
        used = 0
        for index, chunk in enumerate(chunks, start=1):
            text = chunk.text.strip()
            if not text:
                continue
            block = f"[{index}] {_location_label(chunk)}\n{text}"
            if used + len(block) > budget:
                break
            blocks.append(block)
            used += len(block)
        return "\n\n---\n\n".join(blocks)

    def _coerce_question(
        self,
        item: Any,
        chunks: list[RetrievedChunk],
        allowed_types: list[QuizQuestionType],
    ) -> GeneratedQuestion | None:
        if not isinstance(item, dict):
            return None

        question = str(item.get("question") or "").strip()
        if not question:
            return None

        options_raw = item.get("options")
        if not isinstance(options_raw, list) or not 2 <= len(options_raw) <= 6:
            return None
        options = [str(option).strip() for option in options_raw]
        if any(not option for option in options) or len(set(options)) != len(options):
            return None

        raw_answers = item.get("answer_indices")
        if raw_answers is None and "answer_index" in item:
            raw_answers = [item.get("answer_index")]
        if not isinstance(raw_answers, list):
            return None
        answer_indices = sorted(
            {
                value
                for value in raw_answers
                if isinstance(value, int)
                and not isinstance(value, bool)
                and 0 <= value < len(options)
            }
        )
        if not answer_indices:
            return None

        declared = item.get("type")
        question_type = declared if declared in allowed_types else None
        if question_type is None:
            inferred = _infer_type(options, answer_indices)
            if inferred not in allowed_types:
                return None
            question_type = inferred
        question_type = cast(QuizQuestionType, question_type)

        # Per-type shape rules from the spec. A question that cannot be shown
        # and graded unambiguously is dropped, never repaired.
        if question_type == "true_false":
            if len(options) != 2 or options != ["正确", "错误"]:
                return None
            if len(answer_indices) != 1:
                return None
        elif question_type == "single_choice":
            if len(options) != 4 or len(answer_indices) != 1:
                return None
        else:  # multiple_choice
            if len(options) != 4 or not 2 <= len(answer_indices) <= 4:
                return None

        source_index = item.get("source_index")
        chunk = (
            chunks[source_index - 1]
            if isinstance(source_index, int) and 1 <= source_index <= len(chunks)
            else None
        )
        return GeneratedQuestion(
            type=question_type,
            question=question,
            options=options,
            answer_indices=answer_indices,
            explanation=str(item.get("explanation") or "").strip(),
            citation=_citation_for(chunk),
        )

    def _questions_from_llm(
        self,
        raw: str,
        chunks: list[RetrievedChunk],
        *,
        count: int,
        allowed_types: list[QuizQuestionType],
    ) -> list[GeneratedQuestion]:
        decoded = _extract_json(raw)
        items = decoded.get("questions") if decoded else None
        if not isinstance(items, list):
            return []

        questions: list[GeneratedQuestion] = []
        for item in items:
            question = self._coerce_question(item, chunks, allowed_types)
            if question is None:
                logger.warning("dropped an unparsable quiz question")
                continue
            questions.append(question)
            if len(questions) >= count:
                break
        return questions

    def _fallback_candidates(
        self, chunks: list[RetrievedChunk]
    ) -> list[tuple[str, RetrievedChunk]]:
        sentences: list[tuple[str, RetrievedChunk]] = []
        for chunk in chunks:
            for sentence in _sentences(chunk.text):
                sentences.append((sentence, chunk))
        return sentences

    def _build_fallback_questions(
        self,
        chunks: list[RetrievedChunk],
        *,
        count: int,
        allowed_types: list[QuizQuestionType],
    ) -> list[GeneratedQuestion]:
        """Deterministic multi-type fallback used only when offline."""
        sentences = self._fallback_candidates(chunks)
        terms_seen: set[str] = set()
        pool: list[str] = []
        for sentence, _ in sentences:
            for term in _terms_in(sentence):
                if term not in terms_seen:
                    terms_seen.add(term)
                    pool.append(term)

        questions: list[GeneratedQuestion] = []
        used_sentences: set[str] = set()
        for sentence, chunk in sentences:
            if len(questions) >= count:
                break
            if sentence in used_sentences:
                continue
            terms = _terms_in(sentence)
            if not terms:
                continue

            question_type = allowed_types[len(questions) % len(allowed_types)]
            answer = _pick_answer(terms)
            taken = set(pool) | {answer}
            distractors = [
                term
                for term in pool
                if term != answer and term not in sentence and answer not in term
            ][:3]
            if len(distractors) < 3:
                distractors.extend(_mutated_variants(answer, taken))
            distractors = distractors[:3]

            if question_type == "true_false":
                if len(distractors) < 1:
                    continue
                if len(questions) % 2 == 0:
                    statement = sentence
                    answer_indices = [0]
                else:
                    statement = sentence.replace(answer, distractors[0], 1)
                    answer_indices = [1]
                question = GeneratedQuestion(
                    type="true_false",
                    question=f"判断正误：{statement}",
                    options=["正确", "错误"],
                    answer_indices=answer_indices,
                    explanation=f"原文见{_location_label(chunk)}：“{sentence}”",
                    citation=_citation_for(chunk),
                )
            elif question_type == "multiple_choice":
                if len(distractors) < 2:
                    continue
                present = list(dict.fromkeys(terms))
                correct_terms = present[:2] if len(present) >= 2 else [answer]
                needed = 4 - len(correct_terms)
                options = [*correct_terms, *distractors[:needed]]
                if len(options) < 4:
                    continue
                answer_indices = list(range(len(correct_terms)))
                options, answer_indices = _rotate_options(
                    options, answer_indices, len(questions) % len(options)
                )
                question = GeneratedQuestion(
                    type="multiple_choice",
                    question=f"根据原文，下列哪些内容出现在这句话中：“{sentence}”",
                    options=options,
                    answer_indices=answer_indices,
                    explanation=f"正确选项均出自原文{_location_label(chunk)}。",
                    citation=_citation_for(chunk),
                )
            else:
                if len(distractors) < 3:
                    continue
                options = [answer, *distractors]
                options, answer_indices = _rotate_options(
                    options, [0], len(questions) % len(options)
                )
                blanked = sentence.replace(answer, "____", 1)
                question = GeneratedQuestion(
                    type="single_choice",
                    question=f"根据内容填空：“{blanked}”，空缺处应为？",
                    options=options,
                    answer_indices=answer_indices,
                    explanation=f"原文见{_location_label(chunk)}：“{sentence}”",
                    citation=_citation_for(chunk),
                )

            used_sentences.add(sentence)
            questions.append(question)
        return questions

    def _generate_questions(
        self, source: QuizSourceContext, request: QuizGenerateRequest
    ) -> tuple[list[GeneratedQuestion], str, str | None, str]:
        allowed_types = request.question_types
        planned = self.rag.provider_model_for(request.provider)
        offline = request.provider is None and planned == "offline"

        if not offline:
            type_lines = "\n".join(
                f"- {name}: {TYPE_LABELS[name]}" for name in allowed_types
            )
            prompt = QUIZ_PROMPT_TEMPLATE.format(
                count=request.count,
                difficulty_label=DIFFICULTY_LABELS.get(request.difficulty, "中等"),
                type_lines=type_lines,
                context=self._context_text(source.chunks),
            )
            result = GenerationResult()
            raw = self.rag.complete(
                prompt,
                temperature=self.settings.quiz_temperature,
                provider=request.provider,
                result=result,
            )
            if raw:
                questions = self._questions_from_llm(
                    raw,
                    source.chunks,
                    count=request.count,
                    allowed_types=allowed_types,
                )
                if questions:
                    message = ""
                    if len(questions) < request.count:
                        message = (
                            f"部分题目格式不合规或数量不足，已按实际 "
                            f"{len(questions)} 道题成卷。"
                        )
                    return (
                        questions,
                        "llm",
                        result.provider_model or planned,
                        message,
                    )

            if request.provider is not None:
                raise ProviderGenerationError(request.provider)
            raise QuizGenerationError(QUIZ_MODEL_FAILED)

        questions = self._build_fallback_questions(
            source.chunks,
            count=request.count,
            allowed_types=allowed_types,
        )
        if not questions:
            raise QuizGenerationError(QUIZ_GENERATION_FAILED)
        message = FALLBACK_MESSAGE
        if len(questions) < request.count:
            message += f" 内容不足，已按实际 {len(questions)} 道题成卷。"
        return questions, "fallback", "offline", message

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def _active_attempt(self, owner_id: str) -> QuizAttempt | None:
        return self.session.scalar(
            select(QuizAttempt)
            .where(
                QuizAttempt.owner_id == owner_id,
                QuizAttempt.status == "in_progress",
            )
            .order_by(QuizAttempt.started_at.desc())
            .limit(1)
        )

    def _active_summary(self, attempt: QuizAttempt) -> dict[str, Any]:
        quiz = self.session.get(Quiz, attempt.quiz_id)
        return {
            "id": attempt.id,
            "quiz_id": attempt.quiz_id,
            "quiz_title": quiz.title if quiz is not None else "",
            "status": attempt.status,
            "started_at": _as_utc(attempt.started_at).isoformat(),
            "expires_at": (
                _as_utc(attempt.expires_at).isoformat()
                if attempt.expires_at is not None
                else None
            ),
            "current_index": attempt.current_index,
        }

    def generate(
        self, *, owner_id: str, request: QuizGenerateRequest
    ) -> QuizGenerateResponse:
        self._settle_expired(owner_id)
        active = self._active_attempt(owner_id)
        if active is not None and not request.abandon_active:
            raise ActiveAttemptExistsError(self._active_summary(active))

        source = self._resolve_source(owner_id, request)
        questions, generated_by, provider_model, message = self._generate_questions(
            source, request
        )

        now = utc_now()
        try:
            current = self._active_attempt(owner_id)
            if current is not None:
                if not request.abandon_active:
                    raise ActiveAttemptExistsError(self._active_summary(current))
                current.status = "abandoned"
                current.submitted_reason = None

            quiz = Quiz(
                owner_id=owner_id,
                title=source.title,
                source_type=source.source_type,
                document_id=source.document.id if source.document is not None else None,
                source_label=source.label[:256],
                source_excerpt=source.excerpt,
                difficulty=request.difficulty,
                question_types_json=json.dumps(
                    list(request.question_types), ensure_ascii=False
                ),
                question_count=len(questions),
                time_limit_seconds=request.time_limit_seconds,
                questions_json=json.dumps(
                    [question.to_storage() for question in questions],
                    ensure_ascii=False,
                ),
                generated_by=generated_by,
                provider_model=provider_model,
            )
            self.session.add(quiz)
            self.session.flush()

            expires_at = (
                now + timedelta(seconds=request.time_limit_seconds)
                if request.time_limit_seconds is not None
                else None
            )
            attempt = QuizAttempt(
                quiz_id=quiz.id,
                owner_id=owner_id,
                status="in_progress",
                started_at=now,
                expires_at=expires_at,
                answers_json=json.dumps([[] for _ in questions]),
                visited_indices_json="[0]",
            )
            self.session.add(attempt)
            self.session.commit()
            self.session.refresh(quiz)
            self.session.refresh(attempt)
        except Exception:
            self.session.rollback()
            raise

        attempt_response = self._attempt_response(attempt, quiz)
        return QuizGenerateResponse(
            quiz=self._quiz_summary(quiz, attempts=[]),
            attempt=attempt_response,
            questions=attempt_response.questions,
            source_documents=source.source_documents,
            generated_by=cast(Any, generated_by),
            message=message,
        )

    def create_attempt(self, *, owner_id: str, quiz_id: str) -> QuizAttemptResponse:
        self._settle_expired(owner_id)
        quiz = self._get_quiz(owner_id, quiz_id)
        active = self._active_attempt(owner_id)
        if active is not None:
            raise ActiveAttemptExistsError(self._active_summary(active))

        now = utc_now()
        expires_at = (
            now + timedelta(seconds=quiz.time_limit_seconds)
            if quiz.time_limit_seconds is not None
            else None
        )
        attempt = QuizAttempt(
            quiz_id=quiz.id,
            owner_id=owner_id,
            status="in_progress",
            started_at=now,
            expires_at=expires_at,
            answers_json=json.dumps([[] for _ in range(quiz.question_count)]),
            visited_indices_json="[0]",
        )
        try:
            self.session.add(attempt)
            self.session.commit()
            self.session.refresh(attempt)
        except Exception:
            self.session.rollback()
            raise
        return self._attempt_response(attempt, quiz)

    # ------------------------------------------------------------------
    # Attempt state machine
    # ------------------------------------------------------------------
    def _get_quiz(self, owner_id: str, quiz_id: str) -> Quiz:
        quiz = self.session.scalar(
            select(Quiz).where(Quiz.id == quiz_id, Quiz.owner_id == owner_id)
        )
        if quiz is None:
            raise QuizNotFoundError(quiz_id)
        return quiz

    def _get_attempt(self, owner_id: str, attempt_id: str) -> QuizAttempt:
        attempt = self.session.scalar(
            select(QuizAttempt).where(
                QuizAttempt.id == attempt_id,
                QuizAttempt.owner_id == owner_id,
            )
        )
        if attempt is None:
            raise QuizAttemptNotFoundError(attempt_id)
        return attempt

    def _quiz_questions(self, quiz: Quiz) -> list[dict[str, Any]]:
        return [
            item
            for item in _json_list(quiz.questions_json)
            if isinstance(item, dict)
        ]

    def _normalize_answers(
        self, raw: Any, questions: list[dict[str, Any]]
    ) -> list[list[int]]:
        decoded = raw if isinstance(raw, list) else []
        answers: list[list[int]] = []
        for index, question in enumerate(questions):
            option_count = len(question.get("options") or [])
            value = decoded[index] if index < len(decoded) else []
            answers.append(_normalize_indices(value, option_count))
        return answers

    def _attempt_answers(self, attempt: QuizAttempt) -> list[Any]:
        try:
            decoded = json.loads(attempt.answers_json)
        except (TypeError, ValueError):
            return []
        return decoded if isinstance(decoded, list) else []

    def _visited_indices(self, attempt: QuizAttempt, question_count: int) -> list[int]:
        visited = _normalize_indices(
            _json_list(attempt.visited_indices_json), max(1, question_count)
        )
        if not visited:
            visited = [0]
        return visited

    def _effective_duration(
        self,
        attempt: QuizAttempt,
        quiz: Quiz,
        *,
        active_seconds: int | None,
        now: datetime,
    ) -> int:
        physical = max(
            0,
            int((_as_utc(now) - _as_utc(attempt.started_at)).total_seconds()),
        )
        active = (
            max(0, int(active_seconds))
            if active_seconds is not None
            else max(0, int(attempt.duration_seconds or 0))
        )
        cap = max(1, quiz.question_count) * MAX_SECONDS_PER_QUESTION
        return max(0, min(active, physical, cap))

    def _finalize_attempt(
        self,
        attempt: QuizAttempt,
        *,
        reason: str,
        answers: list[list[int]] | None,
        active_seconds: int | None,
        now: datetime,
    ) -> None:
        quiz = self.session.get(Quiz, attempt.quiz_id)
        if quiz is None:
            # A quiz cascade should have removed the attempt; if a stale row is
            # still here, abandoning it keeps the dashboard honest.
            attempt.status = "abandoned"
            attempt.submitted_reason = None
            return

        questions = self._quiz_questions(quiz)
        if answers is None:
            answers = self._normalize_answers(self._attempt_answers(attempt), questions)

        grading: list[dict[str, Any]] = []
        total_points = 0.0
        correct_count = partial_count = wrong_count = 0
        for index, question in enumerate(questions):
            correct = _normalize_indices(
                question.get("answer_indices"), len(question.get("options") or [])
            )
            user = answers[index] if index < len(answers) else []
            points, verdict = _score_question(str(question.get("type")), correct, user)
            total_points += points
            if verdict == "correct":
                correct_count += 1
            elif verdict == "partial":
                partial_count += 1
            else:
                wrong_count += 1
            grading.append(
                {
                    "index": index,
                    "user_indices": user,
                    "correct_indices": correct,
                    "verdict": verdict,
                    "earned_points": points,
                }
            )

        question_count = len(questions)
        attempt.status = "completed"
        attempt.submitted_reason = reason
        attempt.completed_at = now
        attempt.answers_json = json.dumps(answers, ensure_ascii=False)
        attempt.grading_json = json.dumps(grading, ensure_ascii=False)
        attempt.score_percent = (
            round(total_points / question_count * 100) if question_count else 0
        )
        attempt.correct_count = correct_count
        attempt.partial_count = partial_count
        attempt.wrong_count = wrong_count
        attempt.duration_seconds = self._effective_duration(
            attempt, quiz, active_seconds=active_seconds, now=now
        )

    def _settle_expired(self, owner_id: str) -> None:
        now = utc_now()
        attempts = list(
            self.session.scalars(
                select(QuizAttempt).where(
                    QuizAttempt.owner_id == owner_id,
                    QuizAttempt.status == "in_progress",
                    QuizAttempt.expires_at.is_not(None),
                    QuizAttempt.expires_at <= now,
                )
            )
        )
        if not attempts:
            return
        for attempt in attempts:
            self._finalize_attempt(
                attempt,
                reason="timeout",
                answers=None,
                active_seconds=None,
                now=now,
            )
        self.session.commit()

    def get_attempt(self, *, owner_id: str, attempt_id: str) -> QuizAttemptResponse:
        self._settle_expired(owner_id)
        attempt = self._get_attempt(owner_id, attempt_id)
        quiz = self._get_quiz(owner_id, attempt.quiz_id)
        return self._attempt_response(attempt, quiz)

    def get_active_attempt(self, *, owner_id: str) -> QuizAttemptResponse | None:
        self._settle_expired(owner_id)
        attempt = self._active_attempt(owner_id)
        if attempt is None:
            return None
        quiz = self._get_quiz(owner_id, attempt.quiz_id)
        return self._attempt_response(attempt, quiz)

    def patch_attempt(
        self,
        *,
        owner_id: str,
        attempt_id: str,
        request: QuizAttemptPatchRequest,
    ) -> QuizAttemptResponse:
        self._settle_expired(owner_id)
        attempt = self._get_attempt(owner_id, attempt_id)
        quiz = self._get_quiz(owner_id, attempt.quiz_id)
        if attempt.status == "abandoned":
            raise AttemptStateError(ATTEMPT_ABANDONED)
        if attempt.status != "in_progress":
            raise AttemptStateError(ATTEMPT_NOT_ACTIVE)

        questions = self._quiz_questions(quiz)
        if request.answers is not None:
            attempt.answers_json = json.dumps(
                self._normalize_answers(request.answers, questions),
                ensure_ascii=False,
            )
        if request.current_index is not None:
            attempt.current_index = min(
                request.current_index, max(0, len(questions) - 1)
            )
        if request.visited_indices is not None:
            visited = _normalize_indices(request.visited_indices, max(1, len(questions)))
            if not visited:
                visited = [0]
            attempt.visited_indices_json = json.dumps(visited)
        if request.active_seconds is not None:
            attempt.duration_seconds = max(0, request.active_seconds)

        self.session.commit()
        self.session.refresh(attempt)
        return self._attempt_response(attempt, quiz)

    def submit_attempt(
        self,
        *,
        owner_id: str,
        attempt_id: str,
        request: QuizAttemptSubmitRequest,
    ) -> QuizAttemptResponse:
        self._settle_expired(owner_id)
        attempt = self._get_attempt(owner_id, attempt_id)
        quiz = self._get_quiz(owner_id, attempt.quiz_id)
        if attempt.status == "abandoned":
            raise AttemptStateError(ATTEMPT_ABANDONED)
        if attempt.status == "completed":
            return self._attempt_response(attempt, quiz)

        questions = self._quiz_questions(quiz)
        answers = (
            self._normalize_answers(request.answers, questions)
            if request.answers is not None
            else None
        )
        self._finalize_attempt(
            attempt,
            reason=request.reason,
            answers=answers,
            active_seconds=request.active_seconds,
            now=utc_now(),
        )
        self.session.commit()
        self.session.refresh(attempt)
        return self._attempt_response(attempt, quiz)

    def abandon_attempt(
        self, *, owner_id: str, attempt_id: str
    ) -> QuizAttemptResponse:
        self._settle_expired(owner_id)
        attempt = self._get_attempt(owner_id, attempt_id)
        quiz = self._get_quiz(owner_id, attempt.quiz_id)
        if attempt.status == "completed":
            raise AttemptStateError(ATTEMPT_NOT_ACTIVE)
        if attempt.status != "abandoned":
            attempt.status = "abandoned"
            attempt.submitted_reason = None
            self.session.commit()
            self.session.refresh(attempt)
        return self._attempt_response(attempt, quiz)

    # ------------------------------------------------------------------
    # Listing, deletion and statistics
    # ------------------------------------------------------------------
    def list_quizzes(self, *, owner_id: str) -> QuizListResponse:
        quizzes = list(
            self.session.scalars(
                select(Quiz)
                .where(Quiz.owner_id == owner_id)
                .order_by(Quiz.created_at.desc(), Quiz.id.desc())
            )
        )
        if not quizzes:
            return QuizListResponse(quizzes=[], total=0)

        quiz_ids = [quiz.id for quiz in quizzes]
        attempts = list(
            self.session.scalars(
                select(QuizAttempt)
                .where(
                    QuizAttempt.owner_id == owner_id,
                    QuizAttempt.quiz_id.in_(quiz_ids),
                    QuizAttempt.status == "completed",
                )
                .order_by(QuizAttempt.completed_at.desc(), QuizAttempt.started_at.desc())
            )
        )
        grouped: dict[str, list[QuizAttempt]] = {}
        for attempt in attempts:
            grouped.setdefault(attempt.quiz_id, []).append(attempt)

        return QuizListResponse(
            quizzes=[
                self._quiz_summary(quiz, attempts=grouped.get(quiz.id, []))
                for quiz in quizzes
            ],
            total=len(quizzes),
        )

    def delete_quiz(self, *, owner_id: str, quiz_id: str) -> None:
        quiz = self._get_quiz(owner_id, quiz_id)
        self.session.delete(quiz)
        self.session.commit()

    def stats(self, *, owner_id: str) -> QuizStatsResponse:
        quizzes = list(
            self.session.scalars(select(Quiz).where(Quiz.owner_id == owner_id))
        )
        total_quizzes = len(quizzes)
        difficulty_counts = {"easy": 0, "medium": 0, "hard": 0}
        for quiz in quizzes:
            if quiz.difficulty in difficulty_counts:
                difficulty_counts[quiz.difficulty] += 1

        completed = list(
            self.session.scalars(
                select(QuizAttempt).where(
                    QuizAttempt.owner_id == owner_id,
                    QuizAttempt.status == "completed",
                )
            )
        )
        best_by_quiz: dict[str, int] = {}
        for attempt in completed:
            if attempt.score_percent is None:
                continue
            current = best_by_quiz.get(attempt.quiz_id)
            if current is None or attempt.score_percent > current:
                best_by_quiz[attempt.quiz_id] = attempt.score_percent

        completed_quizzes = len(best_by_quiz)
        average_best = (
            round(sum(best_by_quiz.values()) / completed_quizzes, 2)
            if completed_quizzes
            else None
        )
        completion_rate = (
            round(completed_quizzes / total_quizzes, 4) if total_quizzes else 0.0
        )
        return QuizStatsResponse(
            total_quizzes=total_quizzes,
            completed_quizzes=completed_quizzes,
            completion_rate=completion_rate,
            average_best_score=average_best,
            total_duration_seconds=sum(
                int(attempt.duration_seconds or 0) for attempt in completed
            ),
            difficulty_distribution=difficulty_counts,
        )

    # ------------------------------------------------------------------
    # Response mapping
    # ------------------------------------------------------------------
    def _quiz_summary(
        self, quiz: Quiz, *, attempts: list[QuizAttempt]
    ) -> QuizSummaryResponse:
        try:
            question_types = [
                cast(QuizQuestionType, value)
                for value in json.loads(quiz.question_types_json)
            ]
        except (TypeError, ValueError):
            question_types = []
        return QuizSummaryResponse(
            id=quiz.id,
            title=quiz.title,
            source_type=cast(QuizSourceType, quiz.source_type),
            source_label=quiz.source_label,
            document_id=quiz.document_id,
            difficulty=cast(Any, quiz.difficulty),
            question_types=question_types,
            question_count=quiz.question_count,
            time_limit_seconds=quiz.time_limit_seconds,
            generated_by=cast(Any, quiz.generated_by),
            provider_model=quiz.provider_model,
            created_at=quiz.created_at,
            attempts=[self._attempt_summary(attempt) for attempt in attempts],
        )

    @staticmethod
    def _attempt_summary(attempt: QuizAttempt) -> QuizAttemptSummary:
        return QuizAttemptSummary(
            id=attempt.id,
            status=cast(Any, attempt.status),
            submitted_reason=cast(Any, attempt.submitted_reason),
            started_at=attempt.started_at,
            completed_at=attempt.completed_at,
            duration_seconds=attempt.duration_seconds,
            score_percent=attempt.score_percent,
            correct_count=attempt.correct_count,
            partial_count=attempt.partial_count,
            wrong_count=attempt.wrong_count,
        )

    def _attempt_response(
        self, attempt: QuizAttempt, quiz: Quiz
    ) -> QuizAttemptResponse:
        questions = self._quiz_questions(quiz)
        taking = [
            QuizTakingQuestion(
                question_type=cast(QuizQuestionType, question.get("type")),
                question=str(question.get("question") or ""),
                options=[str(option) for option in question.get("options") or []],
            )
            for question in questions
        ]
        answers = self._normalize_answers(self._attempt_answers(attempt), questions)
        visited = self._visited_indices(attempt, len(questions))

        review: list[QuizReviewQuestion] | None = None
        if attempt.status == "completed":
            grading_raw = _json_list(attempt.grading_json)
            grading = {
                int(item["index"]): item
                for item in grading_raw
                if isinstance(item, dict) and isinstance(item.get("index"), int)
            }
            review = []
            for index, question in enumerate(questions):
                correct = _normalize_indices(
                    question.get("answer_indices"), len(question.get("options") or [])
                )
                user = answers[index] if index < len(answers) else []
                points, verdict = _score_question(
                    str(question.get("type")), correct, user
                )
                grade = grading.get(index)
                if isinstance(grade, dict):
                    verdict = str(grade.get("verdict", verdict))
                    earned = grade.get("earned_points")
                    points = float(earned) if isinstance(earned, (int, float)) else points
                citation = question.get("citation")
                review.append(
                    QuizReviewQuestion(
                        question_type=cast(QuizQuestionType, question.get("type")),
                        question=str(question.get("question") or ""),
                        options=[
                            str(option) for option in question.get("options") or []
                        ],
                        answer_indices=correct,
                        explanation=str(question.get("explanation") or ""),
                        citation=(
                            QuizQuestionCitation.model_validate(citation)
                            if isinstance(citation, dict)
                            else None
                        ),
                        user_indices=user,
                        verdict=cast(Any, verdict),
                        earned_points=points,
                    )
                )

        return QuizAttemptResponse(
            id=attempt.id,
            quiz_id=attempt.quiz_id,
            quiz_title=quiz.title,
            source_type=cast(QuizSourceType, quiz.source_type),
            source_label=quiz.source_label,
            document_id=quiz.document_id,
            status=cast(Any, attempt.status),
            submitted_reason=cast(Any, attempt.submitted_reason),
            started_at=attempt.started_at,
            expires_at=attempt.expires_at,
            completed_at=attempt.completed_at,
            duration_seconds=attempt.duration_seconds,
            current_index=attempt.current_index,
            visited_indices=visited,
            answers=answers,
            question_count=len(questions),
            time_limit_seconds=quiz.time_limit_seconds,
            score_percent=attempt.score_percent,
            correct_count=attempt.correct_count,
            partial_count=attempt.partial_count,
            wrong_count=attempt.wrong_count,
            questions=taking,
            review_questions=review,
        )
