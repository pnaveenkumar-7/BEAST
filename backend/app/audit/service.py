from typing import Any

from sqlalchemy.orm import Session

from app.core.ids import new_id
from app.database.models import AuditEvent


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
