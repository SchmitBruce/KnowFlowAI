import logging
import uuid
from typing import Any

from fastapi import APIRouter, HTTPException, Request

from app.models.schemas import ChatRequest, ChatResponse
from app.services.rag_service import rag_service

router = APIRouter()
logger = logging.getLogger(__name__)

# In-memory storage is a known MVP limitation; P1-04 replaces it with persistence.
conversations: dict[str, list[dict[str, str]]] = {}

CHAT_ERROR_DETAIL = "Unable to process the chat request."


@router.post("/", response_model=ChatResponse)
async def chat(payload: ChatRequest, request: Request) -> ChatResponse:
    """Handle a chat message using the RAG service."""
    conversation_id = payload.conversation_id or str(uuid.uuid4())
    conversation = conversations.setdefault(conversation_id, [])
    current_history = [
        *conversation,
        {"role": "user", "content": payload.message},
    ]

    try:
        response, sources = rag_service.query(
            payload.message,
            history=current_history,
            document_id=payload.document_id,
        )
    except Exception:
        logger.exception(
            "chat request failed",
            extra={
                "request_id": getattr(request.state, "request_id", "-"),
                "conversation_id": conversation_id,
                "document_id": payload.document_id,
            },
        )
        raise HTTPException(status_code=500, detail=CHAT_ERROR_DETAIL) from None

    conversation.extend(
        [
            {"role": "user", "content": payload.message},
            {"role": "assistant", "content": response},
        ]
    )

    return ChatResponse(
        response=response,
        conversation_id=conversation_id,
        sources=sources,
    )


@router.get("/conversation/{conversation_id}")
async def get_conversation(conversation_id: str) -> dict[str, Any]:
    """Return the in-memory conversation for the MVP."""
    return {"messages": conversations.get(conversation_id, [])}

