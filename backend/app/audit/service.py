from typing import Any

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.audit.schemas import AuditEventResponse
from app.core.ids import new_id
from app.database.models import AuditEvent, Device


def record_audit(
    db: Session,
    *,
    actor_type: str,
    actor_id: str | None,
    device_id: str | None,
    event_type: str,
    target: str | None,
    outcome: str,
    correlation_id: str,
    details: dict[str, Any] | None = None,
) -> AuditEvent:
    event = AuditEvent(
        id=new_id(),
        actor_type=actor_type,
        actor_id=actor_id,
        device_id=device_id,
        event_type=event_type,
        target=target,
        outcome=outcome,
        correlation_id=correlation_id,
        details_json=details or {},
    )
    db.add(event)
    return event


def list_events(
    db: Session,
    owner_id: str,
    *,
    event_type: str | None = None,
    outcome: str | None = None,
    target: str | None = None,
    limit: int = 100,
) -> list[AuditEventResponse]:
    """Return only events attributable to this owner or one of their devices."""
    owned_devices = select(Device.id).where(Device.owner_id == owner_id)
    statement = (
        select(AuditEvent)
        .where(
            or_(
                AuditEvent.actor_id == owner_id,
                AuditEvent.device_id.in_(owned_devices),
            )
        )
        .order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc())
        .limit(limit)
    )
    if event_type:
        statement = statement.where(AuditEvent.event_type == event_type)
    if outcome:
        statement = statement.where(AuditEvent.outcome == outcome)
    if target:
        statement = statement.where(AuditEvent.target == target)
    return [
        AuditEventResponse(
            id=event.id,
            actor_type=event.actor_type,
            actor_id=event.actor_id,
            device_id=event.device_id,
            event_type=event.event_type,
            target=event.target,
            outcome=event.outcome,
            correlation_id=event.correlation_id,
            details=event.details_json if isinstance(event.details_json, dict) else {},
            created_at=event.created_at,
        )
        for event in db.scalars(statement)
    ]
