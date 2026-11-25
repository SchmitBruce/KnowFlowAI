"""Knowledge-base quiz generation.

A quiz must cover the document rather than echo the one passage that matches a
query, so the context comes from a deterministic slice of stored chunks instead
of a semantic search (embeddings are still zero-filled, KF-007). The LLM is
asked for strict JSON; anything it cannot be parsed into is dropped, and when
no provider answers at all an extractive fill-in-the-blank fallback keeps the
feature usable offline.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.models.schemas import QuizQuestion, QuizResponse
from app.services.document_processor import (
    DocumentProcessor,
    RetrievedChunk,
    get_document_processor,
)
from app.services.rag_service import RAGService, rag_service

logger = logging.getLogger(__name__)

QUIZ_SOURCE_EMPTY = "知识库中还没有可用于出题的文档内容，请先上传并完成索引。"

QUIZ_PROMPT_TEMPLATE = """你是出题助手。请根据文档片段，出 {count} 道{difficulty_label}中文单选题。

[要求]
1. 每题恰好 4 个选项，只有 1 个正确答案；选项必须互不相同、长度相近。
2. 题目必须能仅凭片段内容判断，不要考察片段之外的知识。
3. 干扰项要具体、有迷惑性，不要使用“以上都对”“无法判断”这类选项。
4. explanation 用 1-2 句话说明答案依据。
5. 只输出 JSON 对象，不要 Markdown 代码块，不要任何解释文字。

JSON 结构（questions 恰好 {count} 个元素）：
{{"questions": [
  {{"question": "…", "options": ["…", "…", "…", "…"],
    "answer_index": 0, "explanation": "…", "source_index": 1}}
]}}

source_index 是该题依据的片段编号（从 1 开始）。

[文档片段]
{context}
[结束]

请直接输出 JSON。"""

DIFFICULTY_LABELS = {"easy": "简单", "medium": "中等", "hard": "较难"}

FALLBACK_MESSAGE = "未配置可用的大模型，已根据文档内容生成抽取式填空题。"
# One fallback question needs a sentence long enough to hide a term in and
# three distractor terms; beyond this many the quiz is just noise anyway.
FALLBACK_MAX_QUESTIONS = 10

SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")
TERM_PATTERNS = (
    # Numbers with units survive extraction best: dates, amounts, percentages.
    # Chinese numerals count too: 七年, 三十天, 百分之…
    re.compile(r"[0-9一二三四五六七八九十百千万零]+(?:\.\d+)?(?:%|天|日|年|月|个|人|次|小时|分钟|元|页)?"),
    re.compile(r"[\u4e00-\u9fff]{3,10}"),
)
SENTENCE_MIN_CHARS = 10
# When a short document cannot supply three natural distractors, these stand-in
# characters produce plausible but wrong fill-ins ("七年" -> "七务").
DISTRACTOR_MUTATIONS = "项务制度处理记录模板成本"


def _extract_json(raw: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a reply that may carry prose or fences."""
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


def _location_label(chunk: RetrievedChunk) -> str:
    name = str(chunk.metadata.get("filename") or "未知文档")
    page = chunk.metadata.get("page_number")
    if page is None:
        return f"《{name}》"
    return f"《{name}》第 {page} 页"


@dataclass(frozen=True)
class _FallbackQuestion:
    question: str
    options: list[str]
    answer_index: int
    explanation: str
    source_document: str
    source_page: int | None


def _sentences(text: str) -> list[str]:
    return [
        sentence.strip()
        for sentence in SENTENCE_SPLIT.split(text)
        if sentence and len(sentence.strip()) >= SENTENCE_MIN_CHARS
    ]


def _terms_in(sentence: str) -> list[str]:
    """Candidate blanks in reading order, longest match per position."""
    candidates: list[str] = []
    for pattern in TERM_PATTERNS:
        candidates.extend(match.group(0) for match in pattern.finditer(sentence))
    # Numbers with units can be two characters (七年) and still make the best
    # blanks; drop only single-character noise.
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
    """Prefer a concrete fact (number with unit) over a generic phrase."""
    numeric = [term for term in terms if TERM_PATTERNS[0].fullmatch(term)]
    if numeric:
        return max(numeric, key=len)
    return max(terms, key=len)


def _build_fallback_questions(
    chunks: list[RetrievedChunk], count: int
) -> list[_FallbackQuestion]:
    """Cloze questions: hide one term from a document sentence.

    Deterministic by design — no randomness — so the same knowledge base always
    produces the same offline quiz.
    """
    sentences: list[tuple[str, RetrievedChunk]] = []
    for chunk in chunks:
        for sentence in _sentences(chunk.text):
            sentences.append((sentence, chunk))

    terms_seen: set[str] = set()
    pool: list[str] = []
    for sentence, _ in sentences:
        for term in _terms_in(sentence):
            if term not in terms_seen:
                terms_seen.add(term)
                pool.append(term)

    questions: list[_FallbackQuestion] = []
    used_sentences: set[str] = set()
    for sentence, chunk in sentences:
        if len(questions) >= min(count, FALLBACK_MAX_QUESTIONS):
            break
        terms = _terms_in(sentence)
        if not terms:
            continue
        answer = _pick_answer(terms)
        if sentence in used_sentences:
            continue
        # A distractor that is inside the answer (or contains it) would be
        # either trivially wrong or ambiguously right, so both are dropped.
        distractors = [
            term
            for term in pool
            if term != answer and term not in answer and answer not in term
        ][:3]
        if len(distractors) < 3:
            distractors.extend(_mutated_variants(answer, set(pool) | {answer}))
        distractors = distractors[:3]
        if len(distractors) < 3:
            continue
        used_sentences.add(sentence)

        options = [answer, *distractors]
        # Rotate instead of shuffling: keeps runs deterministic while the
        # correct answer does not always sit at option A.
        rotation = len(questions) % len(options)
        options = options[rotation:] + options[:rotation]
        blanked = sentence.replace(answer, "____", 1)
        questions.append(
            _FallbackQuestion(
                question=f"根据文档内容填空：“{blanked}”，空缺处应为？",
                options=options,
                answer_index=options.index(answer),
                explanation=f"原文见{_location_label(chunk)}：“{sentence}”",
                source_document=str(chunk.metadata.get("filename") or "未知文档"),
                source_page=chunk.metadata.get("page_number"),
            )
        )
    return questions


class QuizService:
    """Build quizzes from stored chunks through the configured LLM providers."""

    def __init__(
        self,
        settings: Settings | None = None,
        processor: DocumentProcessor | Any | None = None,
        rag: RAGService | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._processor = processor
        self._rag = rag

    @property
    def processor(self) -> Any:
        if self._processor is None:
            self._processor = get_document_processor()
        return self._processor

    @property
    def rag(self) -> RAGService:
        if self._rag is None:
            self._rag = rag_service
        return self._rag

    def collect_context(
        self,
        *,
        owner_id: str,
        document_id: str | None,
    ) -> list[RetrievedChunk]:
        """Return an evenly spread slice of stored chunks for the prompt.

        ``list_chunks`` returns chunks in storage order, so for a long document
        the first N would all come from the opening pages. Stride-sampling
        across the full set keeps every part of the document eligible.
        """
        budget = self.settings.quiz_context_chunks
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
        per_document = max(1, budget // max(1, len(groups)))
        for group in groups.values():
            if len(group) <= per_document:
                selected.extend(group)
                continue
            stride = len(group) / per_document
            selected.extend(group[int(index * stride)] for index in range(per_document))
        return selected[:budget]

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

    def _questions_from_llm(
        self,
        chunks: list[RetrievedChunk],
        count: int,
        difficulty: str,
    ) -> list[QuizQuestion] | None:
        prompt = QUIZ_PROMPT_TEMPLATE.format(
            count=count,
            difficulty_label=DIFFICULTY_LABELS.get(difficulty, "中等"),
            context=self._context_text(chunks),
        )
        raw = self.rag.complete(prompt, temperature=self.settings.quiz_temperature)
        if not raw:
            return None

        decoded = _extract_json(raw)
        items = decoded.get("questions") if decoded else None
        if not isinstance(items, list):
            return None

        questions: list[QuizQuestion] = []
        for item in items[:count]:
            if not isinstance(item, dict):
                continue
            source_index = item.get("source_index")
            source = (
                chunks[source_index - 1]
                if isinstance(source_index, int) and 1 <= source_index <= len(chunks)
                else None
            )
            try:
                questions.append(
                    QuizQuestion(
                        question=str(item.get("question") or "").strip(),
                        options=[str(option) for option in item.get("options") or []],
                        answer_index=int(item.get("answer_index", 0)),
                        explanation=str(item.get("explanation") or "").strip(),
                        source_document=(
                            str(source.metadata.get("filename")) if source else None
                        ),
                        source_page=source.metadata.get("page_number") if source else None,
                    )
                )
            except (ValidationError, TypeError, ValueError):
                logger.warning("dropped an unparsable quiz question")
                continue
        return questions or None

    def generate(
        self,
        *,
        owner_id: str,
        document_id: str | None = None,
        count: int = 5,
        difficulty: str = "medium",
    ) -> QuizResponse:
        chunks = self.collect_context(owner_id=owner_id, document_id=document_id)
        if not chunks:
            raise LookupError(QUIZ_SOURCE_EMPTY)

        questions = self._questions_from_llm(chunks, count, difficulty)
        if questions:
            return QuizResponse(
                questions=questions,
                source_documents=sorted(
                    {
                        str(chunk.metadata.get("filename") or "未知文档")
                        for chunk in chunks
                    }
                ),
                generated_by="llm",
            )

        fallback = _build_fallback_questions(chunks, count)
        return QuizResponse(
            questions=[
                QuizQuestion(
                    question=item.question,
                    options=item.options,
                    answer_index=item.answer_index,
                    explanation=item.explanation,
                    source_document=item.source_document,
                    source_page=item.source_page,
                )
                for item in fallback
            ],
            source_documents=sorted(
                {str(chunk.metadata.get("filename") or "未知文档") for chunk in chunks}
            ),
            generated_by="fallback",
            message=FALLBACK_MESSAGE,
        )


quiz_service = QuizService()
