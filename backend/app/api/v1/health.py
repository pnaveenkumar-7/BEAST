from fastapi import APIRouter, Depends, Request
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.auth.dependencies import get_current_user
from app.core.clock import utcnow
from app.core.config import get_settings
from app.database.models import User
from app.database.session import get_db
from app.system.diagnostics import collect_diagnostics

router = APIRouter(tags=["system"])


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
        "environment": settings.environment,
        "timestamp": utcnow(),
        "correlation_id": getattr(request.state, "correlation_id", "unknown"),
    }


@router.get("/system/diagnostics")
def system_diagnostics(
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    return collect_diagnostics(db, owner.id)
