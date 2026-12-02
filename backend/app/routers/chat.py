import logging
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import Session
from starlette.concurrency import iterate_in_threadpool, run_in_threadpool
from starlette.responses import StreamingResponse

from app.core.config import get_settings
from app.core.dependencies import get_current_user
from app.db.database import get_db
from app.db.models import ChatMessage, Conversation, Document, User
from app.models.events import (
    FinishReason,
    StreamClosed,
    StreamError,
    StreamSources,
    StreamStarted,
    StreamToken,
)
from app.models.schemas import (
    ChatMessageResponse,
    ChatRequest,
    ChatResponse,
    ConversationListResponse,
    ConversationRenameRequest,
    ConversationResponse,
    ConversationSummary,
    ModelCatalogResponse,
    SourceChunk,
)
from app.services.conversation_service import (
    ConversationNotFoundError,
    ConversationService,
)
from app.services.document_processor import RetrievedChunk
from app.services.document_service import DocumentNotFoundError, DocumentService
from app.services.rag_service import (
    GenerationResult,
    ProviderUnavailableError,
    rag_service,
)

router = APIRouter()
logger = logging.getLogger(__name__)

CHAT_ERROR_DETAIL = "Unable to process the chat request."
CONVERSATION_NOT_FOUND_DETAIL = "Conversation not found."
DOCUMENT_NOT_FOUND_DETAIL = "Document not found."
DOCUMENT_SWITCH_DETAIL = "已落库会话不能更换关联文档。"
PROVIDER_UNAVAILABLE_DETAIL = "该模型未配置密钥，无法使用。"
GENERATION_FAILED_MESSAGE = "The answer could not be generated. Please retry."
INTERNAL_ERROR_MESSAGE = "The answer could not be completed. Please retry."


def _source_chunks(message: ChatMessage) -> list[SourceChunk]:
    """Validate stored citations, skipping rows written by an older schema."""
    sources: list[SourceChunk] = []
    for item in message.sources():
        try:
            sources.append(SourceChunk.model_validate(item))
        except ValidationError:
            logger.warning(
                "skipping malformed stored source",
                extra={"message_id": message.id},
            )
    return sources


def _message_response(message: ChatMessage) -> ChatMessageResponse:
    return ChatMessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        sources=_source_chunks(message),
        provider_model=message.provider_model,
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


def _conversation_summary(
    conversation: Conversation,
    message_count: int,
    matched_snippet: str | None = None,
) -> ConversationSummary:
    document = conversation.document
    return ConversationSummary(
        id=conversation.id,
        document_id=conversation.document_id,
        document_name=document.original_filename if document is not None else None,
        title=conversation.title,
        message_count=message_count,
        matched_snippet=matched_snippet,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
    )


def _get_conversation(
    service: ConversationService,
    conversation_id: str,
    *,
    owner_id: str,
) -> Conversation:
    try:
        return service.get_conversation(conversation_id, owner_id=owner_id)
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail=CONVERSATION_NOT_FOUND_DETAIL) from None


def _ensure_document_owned(db: Session, document_id: str, owner_id: str) -> None:
    try:
        DocumentService(db).get_document(document_id, owner_id=owner_id)
    except DocumentNotFoundError:
        raise HTTPException(status_code=404, detail=DOCUMENT_NOT_FOUND_DETAIL) from None


@dataclass(frozen=True)
class _ChatPreparation:
    """Validated conversation state shared by the batch and streaming routes."""

    conversation: Conversation
    history: list[dict[str, str]]
    retrieval_document_id: str | None
    is_new: bool


def _prepare_chat(
    payload: ChatRequest,
    db: Session,
    current_user: User,
) -> _ChatPreparation:
    """Validate ownership and resolve or create the target conversation."""
    service = ConversationService(db)
    if payload.document_id is not None:
        _ensure_document_owned(db, payload.document_id, current_user.id)

    if payload.conversation_id:
        conversation = _get_conversation(
            service,
            payload.conversation_id,
            owner_id=current_user.id,
        )
        # The document scope is fixed when the conversation is first stored.
        # Silently attaching one on a later turn would let a thread change
        # sources mid-conversation, so an explicit mismatch is a conflict.
        if payload.document_id is not None and conversation.document_id != payload.document_id:
            raise HTTPException(status_code=409, detail=DOCUMENT_SWITCH_DETAIL)
        history = service.recent_history(
            conversation.id,
            owner_id=current_user.id,
            limit=get_settings().chat_history_limit,
        )
        is_new = False
    else:
        conversation = service.create_conversation(
            owner_id=current_user.id,
            document_id=payload.document_id,
            first_message=payload.message,
        )
        history = []
        is_new = True

    return _ChatPreparation(
        conversation=conversation,
        history=history,
        retrieval_document_id=conversation.document_id or payload.document_id,
        is_new=is_new,
    )


def _persist_exchange(
    engine: Engine | Connection,
    conversation_id: str,
    *,
    owner_id: str,
    user_content: str,
    assistant_content: str,
    sources: list[SourceChunk],
    provider_model: str | None,
) -> str:
    """Store one exchange in its own session and return the assistant message id.

    The streaming generator cannot reuse the request-scoped session: FastAPI
    finalises ``yield`` dependencies before the response body starts streaming.
    """
    session = Session(bind=engine)
    try:
        service = ConversationService(session)
        conversation = service.get_conversation(conversation_id, owner_id=owner_id)
        message = service.record_exchange(
            conversation,
            user_content=user_content,
            assistant_content=assistant_content,
            sources=[source.model_dump() for source in sources],
            provider_model=provider_model,
        )
        return message.id
    finally:
        session.close()


def _delete_empty_conversation(
    engine: Engine | Connection,
    conversation_id: str,
    *,
    owner_id: str,
) -> None:
    """Remove a conversation created for a stream that produced nothing."""
    session = Session(bind=engine)
    try:
        conversation = session.scalar(
            select(Conversation).where(
                Conversation.id == conversation_id,
                Conversation.owner_id == owner_id,
            )
        )
        if conversation is not None:
            session.delete(conversation)
            session.commit()
    finally:
        session.close()


def _document_page_count(
    engine: Engine | Connection,
    document_id: str | None,
    *,
    owner_id: str,
) -> int | None:
    """The document's registered page count, for the coverage disclosure."""
    if document_id is None:
        return None
    session = Session(bind=engine)
    try:
        document = session.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.owner_id == owner_id,
            )
        )
        return document.page_count if document is not None else None
    finally:
        session.close()


async def _event_stream(
    *,
    engine: Engine | Connection,
    conversation_id: str,
    owner_id: str,
    message: str,
    history: list[dict[str, str]],
    document_id: str | None,
    is_new: bool,
    request_id: str,
    provider: str | None,
    planned_provider_model: str | None,
) -> AsyncIterator[str]:
    """Emit the ADR-003 frame sequence and persist what was generated."""
    yield StreamStarted(
        conversation_id=conversation_id,
        provider_model=planned_provider_model,
    ).to_sse()

    chunks: list[RetrievedChunk] = []
    sources: list[SourceChunk] = []
    parts: list[str] = []
    finish_reason: FinishReason = "complete"
    message_id: str | None = None
    first_token_ms: int | None = None
    token_stream = None
    persist_started = False
    result = GenerationResult()

    try:
        try:
            document_page_count = _document_page_count(
                engine, document_id, owner_id=owner_id
            )
            chunks, coverage = await run_in_threadpool(
                rag_service.retrieve,
                message,
                document_id,
                owner_id=owner_id,
                document_page_count=document_page_count,
            )
            sources = rag_service.build_sources(chunks)
        except Exception:
            logger.exception(
                "stream retrieval failed",
                extra={
                    "request_id": request_id,
                    "conversation_id": conversation_id,
                    "document_id": document_id,
                },
            )
            finish_reason = "error"
            yield StreamError(
                code="generation_failed",
                message=GENERATION_FAILED_MESSAGE,
            ).to_sse()
        else:
            yield StreamSources(sources=sources).to_sse()
            started_at = time.perf_counter()
            try:
                token_stream = rag_service.stream_answer(
                    message,
                    chunks,
                    history,
                    coverage=coverage,
                    provider=provider,
                    result=result,
                )
                async for text in iterate_in_threadpool(token_stream):
                    if first_token_ms is None:
                        first_token_ms = int((time.perf_counter() - started_at) * 1000)
                    parts.append(text)
                    yield StreamToken(text=text).to_sse()
            except Exception:
                logger.exception(
                    "stream generation failed",
                    extra={
                        "request_id": request_id,
                        "conversation_id": conversation_id,
                        "document_id": document_id,
                        "partial_chars": sum(len(part) for part in parts),
                    },
                )
                finish_reason = "error"
                yield StreamError(
                    code="generation_failed",
                    message=GENERATION_FAILED_MESSAGE,
                ).to_sse()

        if parts:
            # Set before awaiting: a cancelled await may still have committed in
            # its worker thread, and retrying would duplicate the exchange.
            persist_started = True
            try:
                message_id = await run_in_threadpool(
                    _persist_exchange,
                    engine,
                    conversation_id,
                    owner_id=owner_id,
                    user_content=message,
                    assistant_content="".join(parts),
                    sources=sources,
                    provider_model=result.provider_model,
                )
            except Exception:
                finish_reason = "error"
                logger.exception(
                    "failed to persist a streamed answer",
                    extra={
                        "request_id": request_id,
                        "conversation_id": conversation_id,
                    },
                )

        if finish_reason == "complete":
            logger.info(
                "stream completed",
                extra={
                    "request_id": request_id,
                    "conversation_id": conversation_id,
                    "token_count": len(parts),
                    "first_token_ms": first_token_ms,
                },
            )

        yield StreamClosed(
            conversation_id=conversation_id,
            message_id=message_id,
            finish_reason=finish_reason,
            token_count=len(parts),
            provider_model=result.provider_model or planned_provider_model,
        ).to_sse()
    finally:
        # Cancellation (client disconnect) skips everything after the awaited
        # yield, so best-effort persistence lives here. A local SQLite write is
        # short enough to run inline; awaiting here would raise again.
        if message_id is None and parts and not persist_started:
            try:
                _persist_exchange(
                    engine,
                    conversation_id,
                    owner_id=owner_id,
                    user_content=message,
                    assistant_content="".join(parts),
                    sources=sources,
                    provider_model=result.provider_model,
                )
                logger.info(
                    "persisted a partial answer after the client disconnected",
                    extra={
                        "request_id": request_id,
                        "conversation_id": conversation_id,
                        "partial_chars": sum(len(part) for part in parts),
                    },
                )
            except Exception:
                logger.exception(
                    "failed to persist a partial answer",
                    extra={
                        "request_id": request_id,
                        "conversation_id": conversation_id,
                    },
                )
        elif message_id is None and is_new:
            try:
                _delete_empty_conversation(
                    engine,
                    conversation_id,
                    owner_id=owner_id,
                )
            except Exception:
                logger.exception(
                    "failed to clean up an empty conversation",
                    extra={
                        "request_id": request_id,
                        "conversation_id": conversation_id,
                    },
                )
        if token_stream is not None:
            # Release the provider stream promptly instead of waiting for GC.
            close = getattr(token_stream, "close", None)
            if close is not None:
                try:
                    close()
                except (RuntimeError, ValueError):  # pragma: no cover - worker owns it
                    logger.debug("token stream was still running during close")


@router.post("/", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ChatResponse:
    """Generate a grounded answer and persist the conversation exchange."""
    prep = _prepare_chat(payload, db, current_user)
    conversation = prep.conversation
    current_history = [*prep.history, {"role": "user", "content": payload.message}]
    result = GenerationResult()

    try:
        # Retrieval and generation are blocking; keep them off the event loop
        # like the streaming path does (KF-006).
        response, sources = await run_in_threadpool(
            rag_service.query,
            payload.message,
            history=current_history,
            document_id=prep.retrieval_document_id,
            owner_id=current_user.id,
            provider=payload.provider,
            result=result,
        )
        ConversationService(db).record_exchange(
            conversation,
            user_content=payload.message,
            assistant_content=response,
            sources=[source.model_dump() for source in sources],
            provider_model=result.provider_model,
        )
    except ProviderUnavailableError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=PROVIDER_UNAVAILABLE_DETAIL,
        ) from None
    except Exception:
        db.rollback()
        logger.exception(
            "chat request failed",
            extra={
                "request_id": getattr(request.state, "request_id", "-"),
                "conversation_id": conversation.id,
                "document_id": prep.retrieval_document_id,
            },
        )
        raise HTTPException(status_code=500, detail=CHAT_ERROR_DETAIL) from None

    return ChatResponse(
        response=response,
        conversation_id=conversation.id,
        sources=sources,
    )


@router.post(
    "/stream",
    responses={200: {"content": {"text/event-stream": {}}}},
    response_class=StreamingResponse,
)
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    """Stream a grounded answer as server-sent events (ADR-003, P2-06)."""
    prep = _prepare_chat(payload, db, current_user)
    try:
        # Reject an unavailable explicit model before the first frame; the
        # ``start`` event also carries the resolved signature.
        planned_provider_model = rag_service.provider_model_for(payload.provider)
    except ProviderUnavailableError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail=PROVIDER_UNAVAILABLE_DETAIL,
        ) from None
    # Commit before the first frame: ``start`` publishes this id and the
    # generator persists through a separate session.
    db.commit()
    conversation_id = prep.conversation.id

    return StreamingResponse(
        _event_stream(
            engine=db.get_bind(),
            conversation_id=conversation_id,
            owner_id=current_user.id,
            message=payload.message,
            history=[*prep.history, {"role": "user", "content": payload.message}],
            document_id=prep.retrieval_document_id,
            is_new=prep.is_new,
            request_id=getattr(request.state, "request_id", "-"),
            provider=payload.provider,
            planned_provider_model=planned_provider_model,
        ),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/models", response_model=ModelCatalogResponse)
def list_models(
    current_user: User = Depends(get_current_user),
) -> ModelCatalogResponse:
    """Return the selectable models without exposing credentials."""
    return rag_service.get_model_catalog()


@router.get("/", response_model=ConversationListResponse)
def list_conversations(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    q: str | None = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationListResponse:
    """Return the current user's conversations, most recently updated first."""
    rows, total = ConversationService(db).list_conversations(
        owner_id=current_user.id,
        limit=limit,
        offset=offset,
        query=q,
    )
    return ConversationListResponse(
        conversations=[
            _conversation_summary(conversation, message_count, matched_snippet)
            for conversation, message_count, matched_snippet in rows
        ],
        total=total,
    )


@router.get(
    "/conversation/{conversation_id}",
    response_model=ConversationResponse,
    deprecated=True,
)
def get_conversation_legacy(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationResponse:
    """Return a persisted conversation through the legacy route."""
    conversation = _get_conversation(
        ConversationService(db),
        conversation_id,
        owner_id=current_user.id,
    )
    return _conversation_response(conversation)


@router.get("/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationResponse:
    """Return a persisted conversation and its ordered messages."""
    conversation = _get_conversation(
        ConversationService(db),
        conversation_id,
        owner_id=current_user.id,
    )
    return _conversation_response(conversation)


@router.patch("/{conversation_id}", response_model=ConversationResponse)
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ConversationResponse:
    """Rename an owned conversation without touching its messages."""
    try:
        conversation = ConversationService(db).rename_conversation(
            conversation_id,
            owner_id=current_user.id,
            title=payload.title,
        )
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail=CONVERSATION_NOT_FOUND_DETAIL) from None
    return _conversation_response(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    """Delete an owned conversation and its messages."""
    try:
        ConversationService(db).delete_conversation(
            conversation_id,
            owner_id=current_user.id,
        )
    except ConversationNotFoundError:
        raise HTTPException(status_code=404, detail=CONVERSATION_NOT_FOUND_DETAIL) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
