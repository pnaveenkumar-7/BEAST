from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AuditEventResponse(BaseModel):
    id: str
    actor_type: str
    actor_id: str | None
    device_id: str | None
    event_type: str
    target: str | None
    outcome: str
    correlation_id: str
    details: dict[str, Any]
    created_at: datetime
