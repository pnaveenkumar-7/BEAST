import json
import re
from typing import Any

from fastapi import APIRouter, Depends, Header, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.conversations.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationResponse,
    ConversationUpdate,
)
from app.conversations.service import (
    chat,
    chat_request_correlation,
    create_conversation,
    delete_conversation,
    get_conversation,
    list_conversations,
    rename_conversation,
    search_conversations,
    to_detail_response,
)
from app.core.errors import BEASTError
from app.database.models import User
from app.database.session import get_db

router = APIRouter(prefix="/conversations", tags=["conversations"])

SAFE_IDEMPOTENCY_KEY = re.compile(r"^[A-Za-z0-9._:-]{1,120}$")


def _sse_event(event: str, data: dict[str, Any], event_id: str) -> str:
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=False)
    return f"id: {event_id}\nevent: {event}\ndata: {payload}\n\n"


def _content_chunks(text: str, size: int = 160) -> list[str]:
    return [text[index : index + size] for index in range(0, len(text), size)] or [""]


def _stream_chat(
    response: ChatResponse, idempotency_key: str, correlation_id: str
) -> Any:
    def generate() -> Any:
        yield _sse_event(
            "status",
            {
                "state": "accepted",
                "correlation_id": correlation_id,
                "idempotency_key": idempotency_key,
            },
            idempotency_key,
        )
        for index, chunk in enumerate(_content_chunks(response.assistant_message.content)):
            yield _sse_event(
                "delta",
                {"index": index, "content": chunk},
                idempotency_key,
            )
        yield _sse_event(
            "complete",
            {"response": response.model_dump(mode="json")},
            idempotency_key,
        )

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("", response_model=ConversationResponse, status_code=status.HTTP_201_CREATED)
def create_new_conversation(
    payload: ConversationCreate,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    conversation = create_conversation(db, owner.id, payload.title)
    return ConversationResponse.model_validate(conversation)


@router.get("", response_model=list[ConversationResponse])
def get_conversations(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    return [ConversationResponse.model_validate(item) for item in list_conversations(db, owner.id)]


@router.get("/search", response_model=list[ConversationResponse])
def find_conversations(
    q: str = Query(min_length=1, max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[ConversationResponse]:
    return [
        ConversationResponse.model_validate(item)
        for item in search_conversations(db, owner.id, q, limit)
    ]


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_details(
    conversation_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    return to_detail_response(get_conversation(db, owner.id, conversation_id))


@router.patch("/{conversation_id}", response_model=ConversationResponse)
def rename_existing_conversation(
    conversation_id: str,
    payload: ConversationUpdate,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationResponse:
    conversation = get_conversation(db, owner.id, conversation_id)
    renamed = rename_conversation(
        db,
        owner.id,
        conversation,
        payload.title,
        correlation_id=request.state.correlation_id,
    )
    return ConversationResponse.model_validate(renamed)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_conversation(
    conversation_id: str,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    conversation = get_conversation(db, owner.id, conversation_id)
    delete_conversation(
        db,
        owner.id,
        conversation,
        correlation_id=request.state.correlation_id,
    )


@router.post("/{conversation_id}/messages", response_model=ChatResponse)
def post_message(
    conversation_id: str,
    payload: ChatRequest,
    request: Request,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
    last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    conversation = get_conversation(db, owner.id, conversation_id)
    wants_stream = "text/event-stream" in request.headers.get("accept", "").lower()
    key = idempotency_key or (last_event_id if wants_stream else None)
    if key is not None and not SAFE_IDEMPOTENCY_KEY.fullmatch(key):
        raise BEASTError(
            "Invalid idempotency key",
            code="INVALID_IDEMPOTENCY_KEY",
            status_code=422,
        )
    if wants_stream and key is None:
        raise BEASTError(
            "Streaming chat requires an Idempotency-Key header",
            code="IDEMPOTENCY_KEY_REQUIRED",
            status_code=422,
        )

    response = chat(
        db,
        owner.id,
        conversation,
        content=payload.content,
        correlation_id=request.state.correlation_id,
        idempotency_key=key,
    )
    if wants_stream and key is not None:
        stream_correlation = chat_request_correlation(db, owner.id, key)
        return _stream_chat(response, key, stream_correlation or request.state.correlation_id)
    return response
