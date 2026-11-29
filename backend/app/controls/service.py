from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.controls.schemas import ControlStateResponse, ControlStateUpdate
from app.core.clock import utcnow
from app.core.errors import ConflictError, PolicyDeniedError
from app.database.models import ControlState
from app.domain.schemas import TaskPlan
from app.tools.registry import registry

GLOBAL_CONTROL_ID = "GLOBAL"


def available_categories() -> list[str]:
    return sorted(
        {
            tool.name.split(".", 1)[0]
            for tool in registry.list()
            if "." in tool.name
        }
    )


def get_control_state(db: Session) -> ControlState:
    state = db.get(ControlState, GLOBAL_CONTROL_ID)
    if state is None:
        state = ControlState(
            id=GLOBAL_CONTROL_ID,
            automation_paused=False,
            disabled_tool_categories=[],
        )
        db.add(state)
        db.commit()
        db.refresh(state)
    return state


def to_response(state: ControlState) -> ControlStateResponse:
    return ControlStateResponse(
        automation_paused=state.automation_paused,
        disabled_tool_categories=list(state.disabled_tool_categories),
        available_categories=available_categories(),
        updated_at=state.updated_at,
        updated_by=state.updated_by,
    )


def is_automation_paused(db: Session) -> bool:
    return bool(get_control_state(db).automation_paused)


def assert_automation_allowed(db: Session) -> None:
    if is_automation_paused(db):
        raise ConflictError(
            "Automation is paused by an emergency control",
            code="AUTOMATION_PAUSED",
        )


def tool_categories_allowed(db: Session, plan: TaskPlan) -> bool:
    disabled = set(get_control_state(db).disabled_tool_categories)
    used = {step.tool.split(".", 1)[0] for step in plan.steps}
    return not used.intersection(disabled)


def assert_tool_categories_allowed(db: Session, plan: TaskPlan) -> None:
    disabled = set(get_control_state(db).disabled_tool_categories)
    blocked = sorted(
        {step.tool.split(".", 1)[0] for step in plan.steps}.intersection(disabled)
    )
    if blocked:
        raise PolicyDeniedError(
            "Tool category is disabled by an emergency control",
            code="TOOL_CATEGORY_DISABLED",
            details={"categories": blocked},
        )


def update_controls(
    db: Session,
    owner_id: str,
    payload: ControlStateUpdate,
    *,
    correlation_id: str,
) -> ControlStateResponse:
    state = get_control_state(db)
    if payload.automation_paused is not None:
        state.automation_paused = payload.automation_paused
    if payload.disabled_tool_categories is not None:
        requested = {item.strip().lower() for item in payload.disabled_tool_categories}
        unknown = sorted(requested - set(available_categories()))
        if unknown:
            raise PolicyDeniedError(
                "Unknown tool category",
                code="UNKNOWN_TOOL_CATEGORY",
                details={"categories": unknown},
            )
        state.disabled_tool_categories = sorted(requested)

    state.updated_at = utcnow()
    state.updated_by = owner_id
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="CONTROLS_UPDATED",
        target=GLOBAL_CONTROL_ID,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={
            "automation_paused": state.automation_paused,
            "disabled_tool_categories": list(state.disabled_tool_categories),
        },
    )
    db.commit()
    db.refresh(state)
    return to_response(state)
