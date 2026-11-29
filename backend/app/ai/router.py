from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.models import User

router = APIRouter(prefix="/ai", tags=["ai"])


@router.get("/status")
def ai_status(_: User = Depends(get_current_user)) -> dict[str, object]:
    settings = get_settings()
    key_configured = bool(
        settings.ai_api_key and settings.ai_api_key.get_secret_value().strip()
    )
    enabled = settings.ai_provider != "none" and key_configured
    reason = (
        "Cloud AI is not enabled; deterministic local templates are used."
        if not enabled
        else "Cloud AI provider is configured."
    )
    capabilities = ["local_templates"]
    if enabled:
        capabilities.append("cloud_structured_plan")
    return {
        "provider": settings.ai_provider,
        "model": settings.ai_model,
        "enabled": enabled,
        "key_configured": key_configured,
        "reason": reason,
        "capabilities": capabilities,
    }
