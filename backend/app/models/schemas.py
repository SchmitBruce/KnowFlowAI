from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

# Providers a user may pin as their default generation model.
LlmProviderName = Literal["deepseek", "gemini", "openai"]

# Quiz vocabulary shared by generation, attempt and review payloads (T6).
QuizQuestionType = Literal["single_choice", "multiple_choice", "true_false"]
QuizSourceType = Literal["knowledge_base", "document", "custom_text"]
QuizAttemptStatus = Literal["in_progress", "completed", "abandoned"]
QuizDifficulty = Literal["easy", "medium", "hard"]
QuizVerdict = Literal["correct", "partial", "wrong", "unanswered"]

DEFAULT_QUIZ_QUESTION_TYPES: tuple[QuizQuestionType, ...] = (
    "single_choice",
    "multiple_choice",
    "true_false",
)


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        local, separator, domain = normalized.partition("@")
        if not separator or not local or "." not in domain or domain.startswith("."):
            raise ValueError("A valid email address is required.")
        return normalized


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserResponse(BaseModel):
    id: str
    email: str
    role: Literal["member", "admin"]
    preferred_llm_provider: LlmProviderName | None = None
    created_at: datetime


class UpdatePreferencesRequest(BaseModel):
    preferred_llm_provider: LlmProviderName | None = None


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=12, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    user: UserResponse


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: str | None = None
    document_id: str | None = None
    # Explicit model choice. ``None`` keeps the configured fallback chain.
    provider: LlmProviderName | None = None


class SourceChunk(BaseModel):
    """One retrieved chunk behind an answer (P2-04).

    ``page`` is ``None`` for formats without physical pagination, such as DOCX.
    It is never coerced to ``0``: page 1 is a real address, so a zero would
    fabricate a citation the document does not have.
    """

    document_id: str
    document_name: str
    page: int | None = None
    chunk_index: int | None = None
    text_snippet: str


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    sources: list[SourceChunk] = Field(default_factory=list)


class ChatMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    sources: list[SourceChunk] = Field(default_factory=list)
    provider_model: str | None = None
    created_at: datetime


class ModelCatalogItem(BaseModel):
    """One selectable generation model. Never carries credentials."""

    provider: LlmProviderName
    model_name: str
    label: str
    available: bool


class ModelCatalogResponse(BaseModel):
    """The models this deployment can currently generate with."""

    default_provider: LlmProviderName | None = None
    offline_mode: bool = True
    models: list[ModelCatalogItem] = Field(default_factory=list)


class ConversationSummary(BaseModel):
    """Sidebar-sized view of a conversation without its messages."""

    id: str
    document_id: str | None = None
    document_name: str | None = None
    title: str
    message_count: int = 0
    matched_snippet: str | None = None
    created_at: datetime
    updated_at: datetime


class ConversationListResponse(BaseModel):
    conversations: list[ConversationSummary] = Field(default_factory=list)
    total: int = 0


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=60)

    @field_validator("title")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        normalized = " ".join(value.split())
        if not normalized:
            raise ValueError("A title is required.")
        return normalized


class ConversationResponse(BaseModel):
    id: str
    document_id: str | None = None
    title: str
    messages: list[ChatMessageResponse] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class DocumentInfo(BaseModel):
    id: str
    filename: str
    upload_date: str
    status: str


class UploadResponse(BaseModel):
    message: str
    document_id: str
    filename: str
    # Indexing is asynchronous (ADR-005): the caller polls the document until
    # this flips to "ready" or "failed".
    status: str = "processing"


class KeyInsightItem(BaseModel):
    """One editable insight extracted from a saved document summary."""

    text: str
    page: int | None = None


class SummaryCoverage(BaseModel):
    """How much of the document a streamed summary actually covers.

    ``complete`` is ``True`` only when every stored chunk reached the model;
    documents above ``full_document_chunk_limit`` are sampled and therefore
    report an incomplete analysis.
    """

    included_chunks: int = 0
    total_chunks: int = 0
    complete: bool = False
    total_pages: int | None = None


class DocumentSummaryStreamRequest(BaseModel):
    """Optional model choice for a summary stream; ``None`` uses the default."""

    provider: LlmProviderName | None = None


class DocumentSummarySaveRequest(BaseModel):
    """Validated payload for saving a generated summary."""

    full_summary: str
    key_insights: list[KeyInsightItem] = Field(default_factory=list)

    @field_validator("full_summary")
    @classmethod
    def normalize_full_summary(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("总结内容不能为空。")
        if len(stripped) > 20_000:
            raise ValueError("总结内容不能超过 20000 个字符。")
        return stripped

    @field_validator("key_insights")
    @classmethod
    def normalize_key_insights(
        cls, items: list[KeyInsightItem]
    ) -> list[KeyInsightItem]:
        if len(items) > 15:
            raise ValueError("核心洞察最多 15 条。")
        normalized: list[KeyInsightItem] = []
        for item in items:
            text = item.text.strip()
            if not text:
                raise ValueError("核心洞察内容不能为空。")
            if len(text) > 500:
                raise ValueError("单条核心洞察不能超过 500 个字符。")
            if item.page is not None and item.page < 1:
                raise ValueError("页码必须为正整数。")
            normalized.append(KeyInsightItem(text=text, page=item.page))
        return normalized


class CategoryCount(BaseModel):
    name: str
    count: int


class TagCount(BaseModel):
    name: str
    count: int


class DocumentResponse(BaseModel):
    id: str
    filename: str
    file_type: str = ""
    status: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    error_message: str | None = None
    summary: str | None = None
    category: str | None = None
    tags: list[str] = Field(default_factory=list)
    has_summary: bool = False
    summary_excerpt: str | None = None
    full_summary: str | None = None
    key_insights: list[KeyInsightItem] = Field(default_factory=list)
    summary_updated_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class DocumentUpdateRequest(BaseModel):
    """PATCH payload for knowledge-base metadata; ``None`` clears a field."""

    category: str | None = None
    tags: list[str] | None = None


class CategoryRenameRequest(BaseModel):
    old_name: str = Field(..., min_length=1, max_length=24)
    new_name: str = Field(..., min_length=1, max_length=24)


class CategoryRenameResponse(BaseModel):
    updated_count: int


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20


class DocumentStatsResponse(BaseModel):
    """Knowledge base counters for the management page."""

    total: int = 0
    ready: int = 0
    processing: int = 0
    failed: int = 0
    total_size_bytes: int = 0
    total_pages: int = 0
    total_chunks: int = 0
    by_type: dict[str, int] = Field(default_factory=dict)
    summarized: int = 0
    categories: list[CategoryCount] = Field(default_factory=list)
    tags: list[TagCount] = Field(default_factory=list)


class DocumentPreviewPage(BaseModel):
    page_number: int | None = None
    text: str


class DocumentPreviewResponse(BaseModel):
    """Extracted text for one document.

    ``mode="preview"`` returns only the leading pages, capped at
    ``PREVIEW_MAX_CHARS``. ``mode="reader"`` returns every page, blanks
    included, so the reader can address pages ``1..page_count`` directly.
    ``has_page_numbers`` mirrors the parser: a streamed DOCX without explicit
    page breaks has none, so the reader must not promise page navigation.
    """

    document_id: str
    filename: str
    file_type: Literal["pdf", "docx", "pptx"]
    page_count: int
    pages: list[DocumentPreviewPage] = Field(default_factory=list)
    truncated: bool = False
    has_page_numbers: bool = True


class QuizQuestion(BaseModel):
    """Legacy single-choice question shape kept for ``QuizResponse``."""

    question: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    answer_index: int = Field(ge=0)
    explanation: str = ""
    source_document: str | None = None
    source_page: int | None = None

    @field_validator("options")
    @classmethod
    def options_must_be_distinct(cls, value: list[str]) -> list[str]:
        cleaned = [option.strip() for option in value]
        if any(not option for option in cleaned):
            raise ValueError("Each option needs text.")
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("Options must be distinct.")
        return cleaned

    @model_validator(mode="after")
    def answer_inside_options(self) -> "QuizQuestion":
        if self.answer_index >= len(self.options):
            raise ValueError("answer_index is outside the option range.")
        return self


class QuizResponse(BaseModel):
    questions: list[QuizQuestion] = Field(default_factory=list)
    source_documents: list[str] = Field(default_factory=list)
    generated_by: Literal["llm", "fallback"] = "fallback"
    message: str = ""


class QuizGenerateRequest(BaseModel):
    """Ask for a persistent quiz built from one of three sources.

    ``source_type`` is optional so older callers that only send
    ``document_id`` keep working: a supplied document id means a single-document
    quiz, otherwise the whole ready knowledge base is used.
    """

    source_type: QuizSourceType | None = None
    document_id: str | None = None
    custom_text: str | None = None
    count: int = Field(default=5, ge=1, le=20)
    difficulty: Literal["easy", "medium", "hard"] = "medium"
    question_types: list[QuizQuestionType] = Field(
        default_factory=lambda: list(DEFAULT_QUIZ_QUESTION_TYPES)
    )
    time_limit_seconds: int | None = Field(default=None, ge=60, le=7200)
    provider: LlmProviderName | None = None
    abandon_active: bool = False

    @field_validator("custom_text")
    @classmethod
    def normalize_custom_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        stripped = value.strip()
        if not 50 <= len(stripped) <= 20_000:
            raise ValueError("自定义文本需为 50 到 20000 个字符。")
        return stripped

    @field_validator("question_types")
    @classmethod
    def normalize_question_types(
        cls, value: list[QuizQuestionType]
    ) -> list[QuizQuestionType]:
        if not value:
            raise ValueError("至少选择一种题型。")
        return list(dict.fromkeys(value))

    @model_validator(mode="after")
    def resolve_source(self) -> "QuizGenerateRequest":
        if self.source_type is None:
            if self.document_id is not None:
                self.source_type = "document"
            elif self.custom_text is not None:
                self.source_type = "custom_text"
            else:
                self.source_type = "knowledge_base"

        if self.source_type == "document":
            if not self.document_id:
                raise ValueError("单文档出题需要 document_id。")
            if self.custom_text is not None:
                raise ValueError("单文档出题不能同时提供 custom_text。")
        elif self.source_type == "custom_text":
            if self.custom_text is None:
                raise ValueError("自定义文本出题需要 custom_text。")
            if self.document_id is not None:
                raise ValueError("自定义文本出题不能同时提供 document_id。")
        else:
            if self.document_id is not None:
                raise ValueError("全库出题不能提供 document_id。")
            if self.custom_text is not None:
                raise ValueError("全库出题不能提供 custom_text。")
        return self


class QuizQuestionCitation(BaseModel):
    """Snapshot of the source passage behind one question."""

    document_id: str | None = None
    document_name: str
    page: int | None = None
    chunk_index: int | None = None
    text_snippet: str = ""


class QuizTakingQuestion(BaseModel):
    """Question shown while an attempt is in progress.

    Deliberately excludes ``answer_indices``, ``explanation`` and ``citation``
    so the answer sheet cannot be read from the network payload.
    """

    question_type: QuizQuestionType
    question: str
    options: list[str] = Field(default_factory=list)


class QuizReviewQuestion(QuizTakingQuestion):
    """Question shown after grading, with the correct answer and feedback."""

    answer_indices: list[int] = Field(default_factory=list)
    explanation: str = ""
    citation: QuizQuestionCitation | None = None
    user_indices: list[int] = Field(default_factory=list)
    verdict: QuizVerdict = "wrong"
    earned_points: float = 0.0


class QuizAttemptSummary(BaseModel):
    """Compact completed-attempt row for quiz history."""

    id: str
    status: QuizAttemptStatus
    submitted_reason: Literal["manual", "timeout"] | None = None
    started_at: datetime
    completed_at: datetime | None = None
    duration_seconds: int = 0
    score_percent: int | None = None
    correct_count: int = 0
    partial_count: int = 0
    wrong_count: int = 0


class QuizSummaryResponse(BaseModel):
    """Quiz metadata plus its completed attempts."""

    id: str
    title: str
    source_type: QuizSourceType
    source_label: str
    document_id: str | None = None
    difficulty: Literal["easy", "medium", "hard"]
    question_types: list[QuizQuestionType] = Field(default_factory=list)
    question_count: int = 0
    time_limit_seconds: int | None = None
    generated_by: Literal["llm", "fallback"] = "fallback"
    provider_model: str | None = None
    created_at: datetime
    attempts: list[QuizAttemptSummary] = Field(default_factory=list)


class QuizListResponse(BaseModel):
    quizzes: list[QuizSummaryResponse] = Field(default_factory=list)
    total: int = 0


class QuizAttemptResponse(BaseModel):
    """One attempt. Answers are only present for completed attempts."""

    id: str
    quiz_id: str
    quiz_title: str
    source_type: QuizSourceType
    source_label: str
    document_id: str | None = None
    status: QuizAttemptStatus
    submitted_reason: Literal["manual", "timeout"] | None = None
    started_at: datetime
    expires_at: datetime | None = None
    completed_at: datetime | None = None
    duration_seconds: int = 0
    current_index: int = 0
    visited_indices: list[int] = Field(default_factory=list)
    answers: list[list[int]] = Field(default_factory=list)
    question_count: int = 0
    time_limit_seconds: int | None = None
    score_percent: int | None = None
    correct_count: int = 0
    partial_count: int = 0
    wrong_count: int = 0
    questions: list[QuizTakingQuestion] = Field(default_factory=list)
    review_questions: list[QuizReviewQuestion] | None = None


class QuizGenerateResponse(BaseModel):
    """A freshly generated quiz together with its first attempt."""

    quiz: QuizSummaryResponse
    attempt: QuizAttemptResponse
    # Compatibility with the pre-persistence quiz payload.
    questions: list[QuizTakingQuestion] = Field(default_factory=list)
    source_documents: list[str] = Field(default_factory=list)
    generated_by: Literal["llm", "fallback"] = "fallback"
    message: str = ""


class QuizAttemptPatchRequest(BaseModel):
    """Draft sync while an attempt is in progress."""

    answers: list[list[int]] | None = None
    current_index: int | None = Field(default=None, ge=0)
    visited_indices: list[int] | None = None
    active_seconds: int | None = Field(default=None, ge=0)


class QuizAttemptSubmitRequest(BaseModel):
    """Final answers and the reason this attempt is being submitted."""

    reason: Literal["manual", "timeout"] = "manual"
    answers: list[list[int]] | None = None
    active_seconds: int | None = Field(default=None, ge=0)


class QuizStatsResponse(BaseModel):
    """Real learning-dashboard counters, all derived from stored rows."""

    total_quizzes: int = 0
    completed_quizzes: int = 0
    completion_rate: float = 0.0
    average_best_score: float | None = None
    total_duration_seconds: int = 0
    difficulty_distribution: dict[str, int] = Field(default_factory=dict)


class WorkspaceMetricsResponse(BaseModel):
    """Home-dashboard counters, sharing the knowledge-base/quiz definitions."""

    document_total: int = 0
    document_ready: int = 0
    conversation_total: int = 0
    summarized_total: int = 0
    completed_quiz_count: int = 0
    completed_attempt_count: int = 0


class WorkspaceHealthResponse(BaseModel):
    """Knowledge health ring. ``health_percent`` is null for an empty library."""

    total: int = 0
    ready: int = 0
    processing: int = 0
    failed: int = 0
    health_percent: int | None = None


class WorkspaceReviewAttemptItem(BaseModel):
    """The latest completed attempt of one quiz that still has mistakes."""

    attempt_id: str
    quiz_id: str
    quiz_title: str
    score_percent: int
    mistake_count: int
    completed_at: datetime


class WorkspaceOverviewResponse(BaseModel):
    """Everything the home page renders, read in one atomic session."""

    metrics: WorkspaceMetricsResponse
    health: WorkspaceHealthResponse
    recent_documents: list[DocumentResponse] = Field(default_factory=list)
    review_attempts: list[WorkspaceReviewAttemptItem] = Field(default_factory=list)
