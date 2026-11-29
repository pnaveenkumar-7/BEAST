from fastapi import APIRouter

from app.agent.router import router as agent_router
from app.ai.router import router as ai_router
from app.api.v1.health import router as health_router
from app.audit.router import router as audit_router
from app.auth.router import router as auth_router
from app.controls.router import router as controls_router
from app.conversations.router import router as conversations_router
from app.devices.router import router as devices_router
from app.integrations.router import router as integrations_router
from app.memory.router import documents_router, memory_router
from app.notifications.router import router as notifications_router
from app.productivity.router import notes_router, reminders_router
from app.tasks.router import router as tasks_router
from app.tools.router import router as tools_router
from app.voice.router import router as voice_router
from app.workflows.router import router as workflows_router

router = APIRouter()
router.include_router(audit_router)
router.include_router(auth_router)
router.include_router(agent_router)
router.include_router(health_router)
router.include_router(ai_router)
router.include_router(integrations_router)
router.include_router(conversations_router)
router.include_router(devices_router)
router.include_router(memory_router)
router.include_router(documents_router)
router.include_router(notifications_router)
router.include_router(notes_router)
router.include_router(reminders_router)
router.include_router(tasks_router)
router.include_router(voice_router)
router.include_router(tools_router)
router.include_router(workflows_router)
router.include_router(controls_router)
