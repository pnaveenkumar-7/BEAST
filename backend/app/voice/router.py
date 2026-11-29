from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.core.config import get_settings
from app.database.models import User

router = APIRouter(prefix="/voice", tags=["voice"])


@router.get("/status")
def voice_status(_: User = Depends(get_current_user)) -> dict[str, object]:
    """Report voice configuration without exposing provider credentials."""
    settings = get_settings()
    return {
        "stt_provider": settings.stt_provider,
        "tts_provider": settings.tts_provider,
        "server_side_processing": False,
        "capabilities": ["browser_push_to_talk", "browser_speech_synthesis"],
        "note": (
            "Speech is handled by the browser. Only recognised text is sent to the "
            "server, where it follows the same planning and approval path as typing."
        ),
    }
