from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.conversations.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationCreate,
    ConversationDetailResponse,
    ConversationResponse,
)
from app.conversations.service import (
    chat,
    create_conversation,
    get_conversation,
    list_conversations,
    to_detail_response,
)
from app.database.models import User
from app.database.session import get_db

router = APIRouter(prefix="/conversations", tags=["conversations"])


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


@router.get("/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation_details(
    conversation_id: str,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ConversationDetailResponse:
    return to_detail_response(get_conversation(db, owner.id, conversation_id))


@router.post("/{conversation_id}/messages", response_model=ChatResponse)
def post_message(
    conversation_id: str,
    payload: ChatRequest,
    request: Request,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatResponse:
    conversation = get_conversation(db, owner.id, conversation_id)
    return chat(
        db,
        owner.id,
        conversation,
        content=payload.content,
        correlation_id=request.state.correlation_id,
    )
