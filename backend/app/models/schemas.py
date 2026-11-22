from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class ChatRequest(BaseModel):
    message: str = Field(min_length=1)
    conversation_id: str | None = None
    document_id: str | None = None


class ChatResponse(BaseModel):
    response: str
    conversation_id: str
    sources: list[str] = Field(default_factory=list)


class ChatMessageResponse(BaseModel):
    id: str
    role: Literal["user", "assistant"]
    content: str
    sources: list[str] = Field(default_factory=list)
    created_at: datetime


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

