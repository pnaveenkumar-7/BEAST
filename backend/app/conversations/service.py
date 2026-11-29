import hashlib

from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.conversations.schemas import ChatResponse, ConversationDetailResponse, MessageResponse
from app.core.clock import utcnow
from app.core.errors import ConflictError, NotFoundError
from app.core.ids import new_id
from app.database.models import ChatRequestRecord, Conversation, Message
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


def search_conversations(
    db: Session, owner_id: str, query: str, limit: int
) -> list[Conversation]:
    escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    pattern = f"%{escaped}%"
    return list(
        db.scalars(
            select(Conversation)
            .outerjoin(Message)
            .where(
                Conversation.owner_id == owner_id,
                or_(
                    Conversation.title.ilike(pattern, escape="\\"),
                    Message.content.ilike(pattern, escape="\\"),
                ),
            )
            .distinct()
            .order_by(Conversation.updated_at.desc())
            .limit(limit)
        )
    )


def rename_conversation(
    db: Session,
    owner_id: str,
    conversation: Conversation,
    title: str,
    correlation_id: str,
) -> Conversation:
    previous_title = conversation.title
    conversation.title = title.strip()
    conversation.updated_at = utcnow()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="CONVERSATION_RENAMED",
        target=conversation.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"title_changed": previous_title != conversation.title},
    )
    db.commit()
    db.refresh(conversation)
    return conversation


def delete_conversation(
    db: Session,
    owner_id: str,
    conversation: Conversation,
    correlation_id: str,
) -> None:
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="CONVERSATION_DELETED",
        target=conversation.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"message_count": len(conversation.messages)},
    )
    db.delete(conversation)
    db.commit()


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


def _chat_request_hash(conversation_id: str, content: str) -> str:
    return hashlib.sha256(f"{conversation_id}\0{content}".encode()).hexdigest()


def _find_chat_request(
    db: Session, owner_id: str, idempotency_key: str
) -> ChatRequestRecord | None:
    return db.scalar(
        select(ChatRequestRecord).where(
            ChatRequestRecord.owner_id == owner_id,
            ChatRequestRecord.idempotency_key == idempotency_key,
        )
    )


def chat_request_correlation(
    db: Session, owner_id: str, idempotency_key: str
) -> str | None:
    record = _find_chat_request(db, owner_id, idempotency_key)
    return record.correlation_id if record is not None else None


def chat(
    db: Session,
    owner_id: str,
    conversation: Conversation,
    *,
    content: str,
    correlation_id: str,
    idempotency_key: str | None = None,
) -> ChatResponse:
    request_hash = _chat_request_hash(conversation.id, content)
    record: ChatRequestRecord | None = None
    if idempotency_key:
        record = _find_chat_request(db, owner_id, idempotency_key)
        if record is not None:
            if record.request_hash != request_hash:
                raise ConflictError(
                    "Idempotency key was used for a different chat request",
                    code="CHAT_IDEMPOTENCY_CONFLICT",
                )
            if record.response_json is not None:
                return ChatResponse.model_validate(record.response_json)
        else:
            record = ChatRequestRecord(
                id=new_id(),
                owner_id=owner_id,
                conversation_id=conversation.id,
                idempotency_key=idempotency_key,
                request_hash=request_hash,
                correlation_id=correlation_id,
            )
            db.add(record)
            try:
                db.commit()
            except IntegrityError:
                db.rollback()
                record = _find_chat_request(db, owner_id, idempotency_key)
                if record is None:
                    raise
                if record.request_hash != request_hash:
                    raise ConflictError(
                        "Idempotency key was used for a different chat request",
                        code="CHAT_IDEMPOTENCY_CONFLICT",
                    ) from None
                if record.response_json is not None:
                    return ChatResponse.model_validate(record.response_json)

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
    response = ChatResponse(
        user_message=MessageResponse.model_validate(user_message),
        assistant_message=MessageResponse.model_validate(assistant_message),
        proposal=proposal,
    )

    if record is not None:
        record.response_json = response.model_dump(mode="json")
        record.completed_at = utcnow()
        db.commit()
    return response
