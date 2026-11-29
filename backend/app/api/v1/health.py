import re

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.auth.dependencies import get_current_user
from app.core.clock import utcnow
from app.core.config import get_settings
from app.database.models import User
from app.database.session import get_db
from app.system.capabilities import API_VERSION, CAPABILITIES
from app.system.diagnostics import collect_diagnostics

router = APIRouter(tags=["system"])

SAFE_CLIENT_HEADER = re.compile(r"^[A-Za-z0-9._:-]{1,64}$")


class SystemVersionResponse(BaseModel):
    server_version: str
    api_version: str
    capabilities: list[str]
    client_name: str | None
    client_version: str | None


def _safe_client_header(request: Request, name: str) -> str | None:
    value = request.headers.get(name)
    if value is None or not SAFE_CLIENT_HEADER.fullmatch(value):
        return None
    return value


@router.get("/system/version", response_model=SystemVersionResponse)
def system_version(
    request: Request,
    _: User = Depends(get_current_user),
) -> SystemVersionResponse:
    return SystemVersionResponse(
        server_version=__version__,
        api_version=API_VERSION,
        capabilities=list(CAPABILITIES),
        client_name=_safe_client_header(request, "X-BEAST-Client-Name"),
        client_version=_safe_client_header(request, "X-BEAST-Client-Version"),
    )


@router.get("/system/health")
def system_health(
    request: Request,
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    db.execute(text("SELECT 1"))
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "api_version": API_VERSION,
        "environment": settings.environment,
        "timestamp": utcnow(),
        "correlation_id": getattr(request.state, "correlation_id", "unknown"),
        "client": {
            "name": _safe_client_header(request, "X-BEAST-Client-Name"),
            "version": _safe_client_header(request, "X-BEAST-Client-Version"),
        },
    }


@router.get("/system/diagnostics")
def system_diagnostics(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return collect_diagnostics(db, owner.id)
