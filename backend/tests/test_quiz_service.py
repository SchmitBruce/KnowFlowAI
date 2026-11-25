from __future__ import annotations

import json

import pytest

from app.core.config import Settings
from app.services.document_processor import RetrievedChunk
from app.services.quiz_service import QuizService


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
        self.requests: list[tuple[str, int]] = []

    def list_chunks(self, *, owner_id: str, document_id=None, limit: int = 10):
        self.requests.append((owner_id, document_id or -1, limit))
        return self.chunks[:limit]


class StubRAG:
    def __init__(self, raw: str | None) -> None:
        self.raw = raw
        self.prompts: list[str] = []
        self.temperatures: list[float | None] = []

    def complete(self, prompt: str, *, temperature: float | None = None):
        self.prompts.append(prompt)
        self.temperatures.append(temperature)
        return self.raw


def _service(
    chunks: list[RetrievedChunk],
    raw: str | None,
    settings: Settings | None = None,
) -> tuple[QuizService, StubProcessor, StubRAG]:
    processor = StubProcessor(chunks)
    rag = StubRAG(raw)
    return (
        QuizService(settings=settings or Settings(_env_file=None), processor=processor, rag=rag),
        processor,
        rag,
    )


LLM_JSON = json.dumps(
    {
        "questions": [
            {
                "question": "留存期是多少年？",
                "options": ["七年", "三年", "十年", "三十天"],
                "answer_index": 0,
                "explanation": "片段 [1] 写明留存期为七年。",
                "source_index": 1,
            },
            {
                "question": "审计日志保存在哪个系统？",
                "options": ["审计平台", "网盘", "邮件", "本地磁盘"],
                "answer_index": 0,
                "explanation": "片段 [2] 提到统一写入审计平台。",
                "source_index": 2,
            },
        ]
    },
    ensure_ascii=False,
)


def test_generate_builds_questions_from_the_llm_json() -> None:
    chunks = [
        _chunk("数据留存期为七年，到期后自动删除。", page=2, chunk_index=0),
        _chunk("审计日志统一写入审计平台。", page=3, chunk_index=1),
    ]
    service, processor, rag = _service(chunks, LLM_JSON)

    response = service.generate(owner_id="owner-1", count=2)

    assert response.generated_by == "llm"
    assert response.message == ""
    assert [q.answer_index for q in response.questions] == [0, 0]
    assert response.questions[0].source_document == "handbook.pdf"
    assert response.questions[0].source_page == 2
    assert response.source_documents == ["handbook.pdf"]
    assert "只输出 JSON" in rag.prompts[0]
    assert processor.requests[0][0] == "owner-1"


def test_generate_uses_the_quiz_temperature() -> None:
    service, _, rag = _service([_chunk("内容足够长的一句话，用于出题。")], LLM_JSON)

    service.generate(owner_id="owner-1", count=1)

    assert rag.temperatures == [service.settings.quiz_temperature]


def test_generate_falls_back_when_the_reply_is_not_json() -> None:
    chunks = [_chunk("数据留存期为七年，到期后自动删除。", chunk_index=0)]
    service, _, _ = _service(chunks, "抱歉，我无法输出 JSON。")

    response = service.generate(owner_id="owner-1", count=1)

    assert response.generated_by == "fallback"
    assert response.message
    assert len(response.questions) == 1
    question = response.questions[0]
    assert "____" in question.question
    assert len(set(question.options)) == len(question.options)
    assert "七年" in question.options
    assert question.options[question.answer_index] == "七年"


def test_generate_without_any_provider_still_answers_deterministically() -> None:
    chunks = [
        _chunk("数据留存期为七年，到期后自动删除。", chunk_index=0),
        _chunk("审计日志统一写入审计平台，保存三年。", chunk_index=1),
    ]
    service, _, _ = _service(chunks, None)

    first = service.generate(owner_id="owner-1", count=2)
    second = service.generate(owner_id="owner-1", count=2)

    assert first.generated_by == "fallback"
    assert [q.model_dump() for q in first.questions] == [
        q.model_dump() for q in second.questions
    ]


def test_generate_raises_when_the_knowledge_base_is_empty() -> None:
    service, _, _ = _service([], LLM_JSON)

    with pytest.raises(LookupError):
        service.generate(owner_id="owner-1")


def test_collect_context_spreads_across_a_long_document() -> None:
    chunks = [
        _chunk(f"第 {index} 段的内容足够长，可以参与出题。", chunk_index=index)
        for index in range(120)
    ]
    service, processor, _ = _service(chunks, None)

    selected = service.collect_context(owner_id="owner-1", document_id="doc-1")

    assert len(selected) == service.settings.quiz_context_chunks
    indexes = [chunk.metadata["chunk_index"] for chunk in selected]
    assert max(indexes) > 60, "the tail of the document must be eligible"
    assert processor.requests[0][2] >= 120


def test_collect_context_interleaves_documents() -> None:
    chunks = [
        _chunk(f"文档甲第 {index} 段内容，用于出题。", document_id="doc-a", chunk_index=index)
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
    service, _, _ = _service(chunks, None)

    selected = service.collect_context(owner_id="owner-1", document_id=None)

    documents = {chunk.metadata["document_id"] for chunk in selected}
    assert documents == {"doc-a", "doc-b"}


def test_questions_with_a_broken_shape_are_dropped() -> None:
    raw = json.dumps(
        {
            "questions": [
                {"question": "只有三个选项", "options": ["A", "B", "C"], "answer_index": 0},
                {
                    "question": "正常的题目？",
                    "options": ["对", "不对", "未知", "无"],
                    "answer_index": 1,
                    "explanation": "依据片段。",
                },
            ]
        },
        ensure_ascii=False,
    )
    service, _, _ = _service([_chunk("内容足够长的一句话，用于出题。")], raw)

    response = service.generate(owner_id="owner-1", count=2)

    assert [q.question for q in response.questions] == ["正常的题目？"]
    assert response.questions[0].answer_index == 1


def test_generate_reports_a_lookup_error_for_a_quiz_router() -> None:
    service, _, _ = _service([], LLM_JSON)

    with pytest.raises(LookupError) as excinfo:
        service.generate(owner_id="owner-1")

    assert "知识库" in str(excinfo.value)
