from typing import Any

from fastapi import APIRouter, Depends

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.domain.enums import ToolRisk
from app.tools.registry import registry

router = APIRouter(prefix="/tools", tags=["tools"])


@router.get("")
def list_tools(_: User = Depends(get_current_user)) -> list[dict[str, Any]]:
    return [
        {
            "name": tool.name,
            "description": tool.description,
            "risk": tool.risk.value,
            "permission": tool.permission,
            "timeout_seconds": tool.timeout_seconds,
            "limits": tool.limits,
            "input_schema": tool.input_schema,
            "output_schema": tool.output_schema,
            "undo_behavior": tool.undo_behavior,
        }
        for tool in registry.list()
        if tool.risk is not ToolRisk.PROHIBITED
    ]
