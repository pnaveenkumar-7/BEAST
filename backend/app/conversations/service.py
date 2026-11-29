from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.conversations.schemas import ChatResponse, ConversationDetailResponse, MessageResponse
from app.core.clock import utcnow
from app.core.errors import NotFoundError
from app.core.ids import new_id
from app.database.models import Conversation, Message
from app.planner.local import build_plan_proposal

LOCAL_MODEL = "beast-local-planner"


def create_conversation(db: Session, owner_id: str, title: str) -> Conversation:
    conversation = Conversation(id=new_id(), owner_id=owner_id, title=title.strip())
    db.add(conversation)
    db.commit()
    db.refresh(conversation)
    return conversation


def get_conversation(db: Session, owner_id: str, conversation_id: str) -> Conversation:
    conversation = db.scalar(
        select(Conversation).where(
            Conversation.id == conversation_id,
            Conversation.owner_id == owner_id,
        )
    )
    if conversation is None:
        raise NotFoundError("Conversation not found", code="CONVERSATION_NOT_FOUND")
    return conversation


def list_conversations(db: Session, owner_id: str) -> list[Conversation]:
    return list(
        db.scalars(
            select(Conversation)
            .where(Conversation.owner_id == owner_id)
            .order_by(Conversation.updated_at.desc())
        )
    )


def add_message(
    db: Session,
    conversation: Conversation,
    *,
    role: str,
    content: str,
    model: str | None = None,
) -> Message:
    message = Message(
        id=new_id(),
        conversation_id=conversation.id,
        role=role,
        content=content,
        model=model,
    )
    db.add(message)
    conversation.updated_at = utcnow()
    db.commit()
    db.refresh(message)
    return message


def to_detail_response(conversation: Conversation) -> ConversationDetailResponse:
    return ConversationDetailResponse(
        id=conversation.id,
        title=conversation.title,
        created_at=conversation.created_at,
        updated_at=conversation.updated_at,
        messages=[MessageResponse.model_validate(message) for message in conversation.messages],
    )


def chat(
    db: Session,
    owner_id: str,
    conversation: Conversation,
    *,
    content: str,
    correlation_id: str,
) -> ChatResponse:
    user_message = add_message(db, conversation, role="USER", content=content)
    proposal = build_plan_proposal(
        db,
        owner_id,
        content,
        correlation_id=correlation_id,
    )

    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=proposal.plan.target_device_id if proposal.plan else None,
        event_type="PLAN_PROPOSED",
        target=conversation.id,
        outcome="SUCCESS" if proposal.plan else "NO_PLAN",
        correlation_id=correlation_id,
        details={"has_plan": proposal.plan is not None},
    )
    assistant_message = add_message(
        db,
        conversation,
        role="ASSISTANT",
        content=proposal.message,
        model=LOCAL_MODEL,
    )
    return ChatResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
        proposal=proposal,
    )
