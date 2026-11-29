from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ForbiddenError, UnauthorizedError
from app.database.models import Device
from app.database.session import get_db
from app.devices.service import get_device_by_credential

agent_bearer_scheme = HTTPBearer(auto_error=False, description="BEAST device agent credential")


def get_current_device(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(agent_bearer_scheme),
    db: Session = Depends(get_db),
) -> Device:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise UnauthorizedError("Device credential required")
    device = get_device_by_credential(db, credentials.credentials)
    if device.status == "PAUSED":
        raise ForbiddenError("Device is paused")
    request.state.device_id = device.id
    return device
