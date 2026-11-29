from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.clock import utcnow
from app.core.errors import NotFoundError
from app.core.ids import new_id
from app.database.models import Memory
from app.memory.schemas import (
    MemoryCreate,
    MemoryHit,
    MemoryResponse,
    MemoryUpdate,
)
from app.memory.search import relevance_score


def get_memory(db: Session, owner_id: str, memory_id: str) -> MemoryResponse:
    return MemoryResponse.model_validate(_get_memory(db, owner_id, memory_id))


def _get_memory(db: Session, owner_id: str, memory_id: str) -> Memory:
    memory = db.scalar(
        select(Memory).where(Memory.id == memory_id, Memory.owner_id == owner_id)
    )
    if memory is None:
        raise NotFoundError("Memory not found", code="MEMORY_NOT_FOUND")
    return memory


def create_memory(
    db: Session,
    owner_id: str,
    payload: MemoryCreate,
    *,
    correlation_id: str,
) -> MemoryResponse:
    memory = Memory(
        id=new_id(),
        owner_id=owner_id,
        category=payload.category,
        content=payload.content.strip(),
        source=payload.source,
    )
    db.add(memory)
    db.commit()
    db.refresh(memory)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="MEMORY_CREATED",
        target=memory.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"category": memory.category},
    )
    db.commit()
    return MemoryResponse.model_validate(memory)


def list_memories(
    db: Session,
    owner_id: str,
    *,
    category: str | None = None,
    query: str | None = None,
    limit: int = 100,
) -> list[MemoryResponse]:
    statement = select(Memory).where(Memory.owner_id == owner_id)
    if category:
        statement = statement.where(Memory.category == category)
    statement = statement.order_by(Memory.updated_at.desc()).limit(max(1, min(limit, 500)))
    memories = list(db.scalars(statement))
    if query:
        scored = [
            (relevance_score(query, memory.content), memory)
            for memory in memories
        ]
        scored = [item for item in scored if item[0] > 0]
        scored.sort(key=lambda item: item[0], reverse=True)
        memories = [memory for _, memory in scored]
    return [MemoryResponse.model_validate(memory) for memory in memories]


def search_memories(
    db: Session,
    owner_id: str,
    query: str,
    *,
    limit: int = 10,
) -> list[MemoryHit]:
    statement = select(Memory).where(Memory.owner_id == owner_id).limit(1000)
    hits: list[MemoryHit] = []
    for memory in db.scalars(statement):
        score = relevance_score(query, memory.content)
        if score > 0:
            hits.append(
                MemoryHit(
                    id=memory.id,
                    category=memory.category,
                    content=memory.content,
                    score=score,
                    source=memory.source,
                )
            )
    hits.sort(key=lambda hit: hit.score, reverse=True)
    return hits[: max(1, min(limit, 50))]


def update_memory(
    db: Session,
    owner_id: str,
    memory_id: str,
    payload: MemoryUpdate,
    *,
    correlation_id: str,
) -> MemoryResponse:
    memory = _get_memory(db, owner_id, memory_id)
    if payload.category is not None:
        memory.category = payload.category
    if payload.content is not None:
        memory.content = payload.content.strip()
    if payload.source is not None:
        memory.source = payload.source
    memory.updated_at = utcnow()
    db.commit()
    db.refresh(memory)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="MEMORY_UPDATED",
        target=memory.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"category": memory.category},
    )
    db.commit()
    return MemoryResponse.model_validate(memory)


def delete_memory(
    db: Session,
    owner_id: str,
    memory_id: str,
    *,
    correlation_id: str,
) -> None:
    memory = _get_memory(db, owner_id, memory_id)
    db.delete(memory)
    db.commit()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="MEMORY_DELETED",
        target=memory_id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={},
    )
    db.commit()
