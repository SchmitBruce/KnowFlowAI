from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator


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
    created_at: datetime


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
    created_at: datetime


class ConversationSummary(BaseModel):
    """Sidebar-sized view of a conversation without its messages."""

    id: str
    document_id: str | None = None
    document_name: str | None = None
    title: str
    message_count: int = 0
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


class DocumentResponse(BaseModel):
    id: str
    filename: str
    status: str
    file_size_bytes: int
    page_count: int
    chunk_count: int
    error_message: str | None = None
    summary: str | None = None
    created_at: datetime
    updated_at: datetime


class DocumentListResponse(BaseModel):
    documents: list[DocumentResponse] = Field(default_factory=list)
    total: int = 0
    page: int = 1
    page_size: int = 20

