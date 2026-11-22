import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.database import get_db
from app.db.models import ChatMessage, Conversation
from app.models.schemas import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    ConversationResponse,
)
from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationService,
)
from app.services.rag_service import rag_service

router = APIRouter()
logger = logging.getLogger(__name__)

CHAT_ERROR_DETAIL = "Unable to process the chat request."
CONVERSATION_NOT_FOUND_DETAIL = "Conversation not found."
DOCUMENT_SWITCH_DETAIL = "A conversation cannot be switched to a different document."


def _message_response(message: ChatMessage) -> ChatMessageResponse:
    return ChatMessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        sources=message.sources(),
        created_at=message.created_at,
    )


def _conversation_response(conversation: Conversation) -> ConversationResponse:
    return ConversationResponse(
        id=conversation.id,
        document_id=conversation.document_id,
        title=conversation.title,
        messages=[_message_response(message) for message in conversation.messages],
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _get_conversation(service: ConversationService, conversation_id: str) -> Conversation:
    try:
        return service.get_conversation(conversation_id)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail=CONVERSATION_NOT_FOUND_DETAIL) from None


@router.post("/", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ChatResponse:
    """Generate a grounded answer and persist the conversation exchange."""
    service = ConversationService(db)
    if payload.conversation_id:
        conversation = _get_conversation(service, payload.conversation_id)
        if (
            conversation.document_id is not None
            and payload.document_id is not None
            and conversation.document_id != payload.document_id
        ):
            raise HTTPException(status_code=409, detail=DOCUMENT_SWITCH_DETAIL)
        history = service.recent_history(
            conversation.id,
            limit=get_settings().chat_history_limit,
        )
        if conversation.document_id is None and payload.document_id is not None:
            conversation.document_id = payload.document_id
    else:
        conversation = service.create_conversation(
            document_id=payload.document_id,
            first_message=payload.message,
        )
        history = []

    current_history = [
        *history,
        {"role": "user", "content": payload.message},
    ]
    retrieval_document_id = conversation.document_id or payload.document_id

    try:
        response, sources = rag_service.query(
            payload.message,
            history=current_history,
            document_id=retrieval_document_id,
        )
        service.record_exchange(
            conversation,
            user_content=payload.message,
            assistant_content=response,
            sources=sources,
        )
    except Exception:
        db.rollback()
        logger.exception(
            "chat request failed",
            extra={
                "request_id": getattr(request.state, "request_id", "-"),
                "conversation_id": conversation.id,
                "document_id": retrieval_document_id,
            },
        )
        raise HTTPException(status_code=500, detail=CHAT_ERROR_DETAIL) from None

    return ChatResponse(
        response=response,
        conversation_id=conversation.id,
        sources=sources,
    )


@router.get(
    "/conversation/{conversation_id}",
    response_model=ConversationResponse,
    deprecated=True,
)
def get_conversation_legacy(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Return a persisted conversation through the legacy route."""
    conversation = _get_conversation(ConversationService(db), conversation_id)
    return _conversation_response(conversation)


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
) -> ConversationResponse:
    """Return a persisted conversation and its ordered messages."""
    conversation = _get_conversation(ConversationService(db), conversation_id)
    return _conversation_response(conversation)
