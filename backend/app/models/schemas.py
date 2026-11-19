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


class DocumentInfo(BaseModel):
    id: str
    filename: str
    upload_date: str
    status: str


class UploadResponse(BaseModel):
    message: str
    document_id: str
    filename: str

