from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.audit.schemas import AuditEventResponse
from app.audit.service import list_events
from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db

router = APIRouter(prefix="/audit", tags=["audit"])


@router.get("/events", response_model=list[AuditEventResponse])
def get_audit_events(
    event_type: str | None = Query(default=None, min_length=1, max_length=120),
    outcome: str | None = Query(default=None, min_length=1, max_length=32),
    target: str | None = Query(default=None, min_length=1, max_length=512),
    limit: int = Query(default=100, ge=1, le=200),
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AuditEventResponse]:
    return list_events(
        db,
        owner.id,
        event_type=event_type,
        outcome=outcome,
        target=target,
        limit=limit,
    )
