"""Single-document summary generation (T5).

The service is deliberately side-effect free: it reads chunks and streams a
summary plus key insights, but never persists anything. Saving is a separate
``PUT`` so the browser can hold an editable draft first (workspace-v2-spec
§4.3, §6.4).

Provider rules follow the global invariant: an explicitly requested provider
that is not configured raises ``ProviderUnavailableError`` (the router maps it
to ``409``), and an explicit provider that fails before its first token emits
an ``error`` frame instead of silently falling back. Only ``provider=None`` on
a deployment with no usable model takes the deterministic offline path.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from app.core.config import Settings, get_settings
from app.db.models import Document
from app.models.events import (
    StreamEvent,
    SummaryStreamClosed,
    SummaryStreamError,
    SummaryStreamInsights,
    SummaryStreamStarted,
    SummaryStreamToken,
)
from app.models.schemas import KeyInsightItem, SummaryCoverage
from app.services.document_processor import (
    DocumentProcessor,
    RetrievedChunk,
    get_document_processor,
)
from app.services.rag_service import (
    CoverageInfo,
    ProviderGenerationError,
    ProviderUnavailableError,
    RAGService,
    rag_service,
)

logger = logging.getLogger(__name__)

# The model writes the prose summary first and then this sentinel, so the
# relay can stop forwarding tokens the moment the structured block begins and
# the browser never renders half a JSON object inside the summary body.
KEY_INSIGHTS_SENTINEL = "<<<KEY_INSIGHTS_JSON>>>"

MIN_INSIGHTS = 3
MAX_INSIGHTS = 7
INSIGHT_MAX_CHARS = 500

SUMMARY_ERROR_MESSAGE = "文档总结生成失败，请稍后重试。"
EMPTY_DOCUMENT_MESSAGE = "未找到可用于总结的文档内容，请重新索引后再试。"
PROVIDER_UNAVAILABLE_MESSAGE = "该模型未配置密钥，无法使用。"

SUMMARY_INSTRUCTION = f"""请为整份文档生成一份结构化的中文全文总结。

[输出要求]
1. 先输出 Markdown 格式的全文总结，覆盖文档主旨、关键论点、重要事实与结论。
2. 全文总结写完后，另起一行输出且仅输出一次分隔哨兵：{KEY_INSIGHTS_SENTINEL}
3. 哨兵之后只输出一个 JSON 对象，不要使用 Markdown 代码块：
   {{"insights": [{{"text": "…", "page": 1}}, ...]}}
4. insights 必须包含 3 到 7 条，每条不超过 500 字；page 为引用依据的页码，无法确定时用 null。
5. JSON 之后不要输出任何内容。"""

_SENTENCE_SPLIT = re.compile(r"(?<=[。！？；!?;])\s*|\n+")


@dataclass(frozen=True)
class _Selection:
    """The chunks that will reach the model plus their coverage report."""

    chunks: list[RetrievedChunk]
    coverage: SummaryCoverage


def _sentences(text: str) -> list[str]:
    return [part.strip() for part in _SENTENCE_SPLIT.split(text) if part and part.strip()]


def _page_of(chunk: RetrievedChunk) -> int | None:
    page = chunk.metadata.get("page_number")
    return page if isinstance(page, int) else None


def _evenly_spaced_sample(chunks: list[RetrievedChunk], limit: int) -> list[RetrievedChunk]:
    """Keep the first and last chunk and fill the middle at even intervals.

    ``round`` on the endpoints guarantees ``chunks[0]`` and ``chunks[-1]``
    survive; every other position lands proportionally across the document so
    a long file is not represented by its opening pages alone.
    """
    total = len(chunks)
    if limit >= total:
        return list(chunks)
    if limit <= 1:
        return [chunks[0]]

    indices: list[int] = []
    seen: set[int] = set()
    for position in range(limit):
        index = round(position * (total - 1) / (limit - 1))
        if index not in seen:
            seen.add(index)
            indices.append(index)
    return [chunks[index] for index in indices]


def _relay_until_sentinel(deltas: Iterator[str]) -> Iterator[tuple[bool, str]]:
    """Split a token stream at ``KEY_INSIGHTS_SENTINEL``.

    Yields ``(is_insights, text)``. Summary text is forwarded as it arrives
    while holding back the last few characters that could be a partial
    sentinel prefix, so the sentinel itself is never rendered as prose.
    """
    sentinel = KEY_INSIGHTS_SENTINEL
    buffer = ""
    seen = False
    hold = len(sentinel) - 1

    for delta in deltas:
        if seen:
            if delta:
                yield True, delta
            continue

        buffer += delta
        index = buffer.find(sentinel)
        if index != -1:
            if index > 0:
                yield False, buffer[:index]
            remainder = buffer[index + len(sentinel) :]
            seen = True
            buffer = ""
            if remainder:
                yield True, remainder
            continue

        if len(buffer) > hold:
            cut = len(buffer) - hold
            emit, buffer = buffer[:cut], buffer[cut:]
            yield False, emit

    if not seen and buffer:
        yield False, buffer


def _extract_json_object(raw: str) -> dict[str, Any] | None:
    """Pull the first JSON object out of a reply that may carry fences."""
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


def _coerce_insights(raw: str) -> list[KeyInsightItem]:
    """Validate the model's JSON block into at most seven clean insights."""
    decoded = _extract_json_object(raw)
    if decoded is None:
        return []
    items = decoded.get("insights") or decoded.get("key_insights")
    if not isinstance(items, list):
        return []

    insights: list[KeyInsightItem] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text") or "").strip()
        if not text:
            continue
        text = text[:INSIGHT_MAX_CHARS]
        page = item.get("page")
        normalized_page = page if isinstance(page, int) and page > 0 else None
        key = text.casefold()
        if key in seen:
            continue
        seen.add(key)
        insights.append(KeyInsightItem(text=text, page=normalized_page))
        if len(insights) >= MAX_INSIGHTS:
            break
    return insights


def _insights_from_summary(text: str) -> list[KeyInsightItem]:
    """Extract key sentences from prose when the JSON block cannot be parsed."""
    insights: list[KeyInsightItem] = []
    seen: set[str] = set()
    for sentence in _sentences(text):
        cleaned = sentence.lstrip("#>-*` ").strip()
        if len(cleaned) < 8:
            continue
        cleaned = cleaned[:INSIGHT_MAX_CHARS]
        key = cleaned.casefold()
        if key in seen:
            continue
        seen.add(key)
        insights.append(KeyInsightItem(text=cleaned, page=None))
        if len(insights) >= MAX_INSIGHTS:
            break
    return insights


class SummaryService:
    """Read one document's chunks and stream a summary without writing."""

    def __init__(
        self,
        settings: Settings | None = None,
        processor: DocumentProcessor | Any | None = None,
        rag: RAGService | Any | None = None,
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
    def rag(self) -> Any:
        if self._rag is None:
            self._rag = rag_service
        return self._rag

    def provider_model_for(self, provider: str | None) -> str:
        """Resolve the model signature, raising for an unconfigured choice."""
        return self.rag.provider_model_for(provider)

    def _select_chunks(
        self,
        chunks: list[RetrievedChunk],
        *,
        page_count: int | None,
    ) -> _Selection:
        ordered = sorted(
            chunks,
            key=lambda chunk: (
                str(chunk.metadata.get("document_id") or ""),
                int(chunk.metadata.get("chunk_index") or 0),
            ),
        )
        total = len(ordered)
        limit = self.settings.full_document_chunk_limit
        if total <= limit:
            selected = ordered
            complete = total > 0
        else:
            selected = _evenly_spaced_sample(ordered, limit)
            complete = False

        return _Selection(
            chunks=selected,
            coverage=SummaryCoverage(
                included_chunks=len(selected),
                total_chunks=total,
                complete=complete,
                total_pages=page_count if page_count and page_count > 0 else None,
            ),
        )

    @staticmethod
    def _coverage_info(coverage: SummaryCoverage) -> CoverageInfo:
        return CoverageInfo(
            included_chunks=coverage.included_chunks,
            total_chunks=coverage.total_chunks,
            complete=coverage.complete,
            total_pages=coverage.total_pages,
        )

    @staticmethod
    def _summary_stream_pieces(text: str) -> Iterator[str]:
        """Split prose into line-sized deltas that concatenate back to ``text``."""
        lines = text.split("\n")
        for index, line in enumerate(lines):
            piece = line if index == len(lines) - 1 else f"{line}\n"
            if piece:
                yield piece

    def _offline_extract(
        self, chunks: list[RetrievedChunk]
    ) -> tuple[str, list[KeyInsightItem]]:
        """Deterministic extractive summary used when no model is configured.

        Each selected chunk contributes its first and last sentence (page
        labels preserved); insights are the same sentences, trimmed to the
        3..7 contract.
        """
        sections: list[str] = []
        insights: list[KeyInsightItem] = []
        seen: set[str] = set()

        def add_insight(sentence: str, page: int | None) -> None:
            if len(insights) >= MAX_INSIGHTS:
                return
            text = " ".join(sentence.split())
            if not text:
                return
            text = text[:INSIGHT_MAX_CHARS]
            key = text.casefold()
            if key in seen:
                return
            seen.add(key)
            insights.append(KeyInsightItem(text=text, page=page))

        for chunk in chunks:
            sentences = _sentences(chunk.text)
            if not sentences:
                continue
            page = _page_of(chunk)
            first, last = sentences[0], sentences[-1]
            label = f"第 {page} 页" if page is not None else "正文"
            body = first if first == last else f"{first} {last}"
            sections.append(f"- {label}：{body}")
            add_insight(first, page)
            if last != first:
                add_insight(last, page)

        if sections:
            full_summary = "## 全文总结\n\n" + "\n".join(sections)
        else:
            full_summary = "## 全文总结\n\n该文档暂无可提取的文本内容。"

        # Very short documents may not supply three sentences; widen the pool
        # to whole chunks and finally to deterministic meta lines.
        if len(insights) < MIN_INSIGHTS:
            for chunk in chunks:
                add_insight(" ".join(chunk.text.split()), _page_of(chunk))
                if len(insights) >= MIN_INSIGHTS:
                    break
        meta = (
            f"该文档共 {len(chunks)} 个内容分块，以上为离线抽取结果。",
            "离线模式仅做抽取式归纳，未调用大语言模型。",
            "配置可用的大模型后可重新生成更完整的总结。",
        )
        for line in meta:
            if len(insights) >= MIN_INSIGHTS:
                break
            add_insight(line, None)

        return full_summary, insights[:MAX_INSIGHTS]

    def _finalize_insights(
        self,
        raw_json: str,
        full_summary: str,
        chunks: list[RetrievedChunk],
    ) -> list[KeyInsightItem]:
        """Return a valid 3..7 list, salvaging the summary when JSON is bad."""
        parsed = _coerce_insights(raw_json)
        if len(parsed) >= MIN_INSIGHTS:
            return parsed[:MAX_INSIGHTS]

        from_summary = _insights_from_summary(full_summary)
        if len(from_summary) >= MIN_INSIGHTS:
            return from_summary[:MAX_INSIGHTS]

        _, fallback = self._offline_extract(chunks)
        return fallback

    def _stream_offline(
        self, document_id: str, chunks: list[RetrievedChunk]
    ) -> Iterator[StreamEvent]:
        full_summary, insights = self._offline_extract(chunks)
        for piece in self._summary_stream_pieces(full_summary):
            yield SummaryStreamToken(text=piece)
        yield SummaryStreamInsights(items=insights)
        yield SummaryStreamClosed(document_id=document_id, finish_reason="complete")

    def _stream_llm(
        self,
        *,
        document_id: str,
        chunks: list[RetrievedChunk],
        coverage: SummaryCoverage,
        provider: str,
    ) -> Iterator[StreamEvent]:
        parts: list[str] = []
        insights_raw: list[str] = []

        try:
            deltas = self.rag.stream_answer(
                SUMMARY_INSTRUCTION,
                chunks,
                None,
                coverage=self._coverage_info(coverage),
                provider=provider,
            )
            for is_insights, text in _relay_until_sentinel(deltas):
                if not text:
                    continue
                if is_insights:
                    insights_raw.append(text)
                    continue
                parts.append(text)
                yield SummaryStreamToken(text=text)
        except (ProviderUnavailableError, ProviderGenerationError):
            logger.exception(
                "summary provider failed", extra={"document_id": document_id}
            )
            yield SummaryStreamError(
                code="generation_failed", message=SUMMARY_ERROR_MESSAGE
            )
            yield SummaryStreamClosed(document_id=document_id, finish_reason="error")
            return
        except Exception:
            logger.exception(
                "summary generation failed", extra={"document_id": document_id}
            )
            yield SummaryStreamError(
                code="generation_failed", message=SUMMARY_ERROR_MESSAGE
            )
            yield SummaryStreamClosed(document_id=document_id, finish_reason="error")
            return

        full_summary = "".join(parts)
        insights = self._finalize_insights("".join(insights_raw), full_summary, chunks)
        yield SummaryStreamInsights(items=insights)
        yield SummaryStreamClosed(document_id=document_id, finish_reason="complete")

    def stream_events(
        self,
        *,
        owner_id: str,
        document_id: str,
        provider: str | None,
        page_count: int | None,
    ) -> Iterator[StreamEvent]:
        """Yield the summary SSE frames without touching the database."""
        try:
            planned = self.provider_model_for(provider)
        except ProviderUnavailableError:
            yield SummaryStreamError(
                code="generation_failed", message=PROVIDER_UNAVAILABLE_MESSAGE
            )
            yield SummaryStreamClosed(document_id=document_id, finish_reason="error")
            return

        offline = provider is None and planned == "offline"

        try:
            chunks = self.processor.get_all_chunks(
                owner_id=owner_id, document_id=document_id
            )
        except Exception:
            logger.exception(
                "summary chunk read failed", extra={"document_id": document_id}
            )
            yield SummaryStreamError(
                code="internal_error", message=SUMMARY_ERROR_MESSAGE
            )
            yield SummaryStreamClosed(document_id=document_id, finish_reason="error")
            return

        selection = self._select_chunks(chunks, page_count=page_count)
        yield SummaryStreamStarted(
            document_id=document_id,
            coverage=selection.coverage,
            offline_fallback=offline,
            provider_model=planned,
        )

        if not selection.chunks:
            yield SummaryStreamError(
                code="generation_failed", message=EMPTY_DOCUMENT_MESSAGE
            )
            yield SummaryStreamClosed(document_id=document_id, finish_reason="error")
            return

        if offline:
            yield from self._stream_offline(document_id, selection.chunks)
            return

        # ``None`` with a configured model resolves to the default provider; the
        # name is taken from the signature so the stream runs against exactly
        # the model the ``start`` frame advertised.
        selected_provider = provider if provider is not None else planned.split("/", 1)[0]
        yield from self._stream_llm(
            document_id=document_id,
            chunks=selection.chunks,
            coverage=selection.coverage,
            provider=selected_provider,
        )


summary_service = SummaryService()


def stream_document_summary(
    document: Document,
    *,
    provider: str | None = None,
) -> Iterator[str]:
    """Stream one document's summary as ready-to-send SSE frames.

    Reads every stored chunk of ``document`` through the shared processor and
    writes nothing: the client saves an edited draft through the separate save
    endpoint. ``provider`` is resolved before iteration starts so an explicit
    choice without a configured key raises ``ProviderUnavailableError`` instead
    of failing halfway through a response.
    """
    summary_service.provider_model_for(provider)
    events = summary_service.stream_events(
        owner_id=document.owner_id,
        document_id=document.id,
        provider=provider,
        page_count=document.page_count or None,
    )

    def _frames() -> Iterator[str]:
        for event in events:
            yield event.to_sse()

    return _frames()
