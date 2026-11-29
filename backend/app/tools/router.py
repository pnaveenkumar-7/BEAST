from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.devices.service import execution_context, get_device
from app.domain.enums import ToolRisk
from app.tools.arguments import DeleteArgs, OperationsArgs, operation_dicts
from app.tools.handlers import execute_tool
from app.tools.registry import registry

router = APIRouter(prefix="/tools", tags=["tools"])


@router.post("/preview")
def preview_changes(
    payload: OperationsArgs,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    device = get_device(db, owner.id, payload.device_id)
    context = execution_context(db, device)
    return execute_tool(
        "files.preview_changes",
        {
            "device_id": payload.device_id,
            "root_id": payload.root_id,
            "operations": operation_dicts(payload),
        },
        context,
    )


@router.post("/preview-delete")
def preview_delete_changes(
    payload: DeleteArgs,
    owner: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    device = get_device(db, owner.id, payload.device_id)
    context = execution_context(db, device)
    return execute_tool(
        "files.preview_delete",
        {
            "device_id": payload.device_id,
            "root_id": payload.root_id,
            "paths": payload.paths,
            "confirm_bulk": payload.confirm_bulk,
        },
        context,
    )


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
