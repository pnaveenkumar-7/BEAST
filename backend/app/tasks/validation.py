from sqlalchemy.orm import Session

from app.controls.service import assert_automation_allowed, assert_tool_categories_allowed
from app.core.errors import ConflictError, PolicyDeniedError
from app.database.models import Approval, Task
from app.domain.schemas import ApprovalRecord, TaskPlan
from app.policy.engine import PolicyDecision, PolicyEngine
from app.tools.registry import registry

OWNER_PERMISSIONS = {"files.read", "files.write", "system.read"}


def latest_approval(db: Session, task: Task) -> ApprovalRecord | None:
    approval = (
        db.query(Approval)
        .filter(Approval.task_id == task.id, Approval.decision == "APPROVED")
        .order_by(Approval.decided_at.desc())
        .first()
    )
    if approval is None:
        return None
    return ApprovalRecord(
        plan_hash=approval.plan_hash,
        decision="APPROVED",  # type: ignore[arg-type]
        approver_id=approval.approver_id,
        expires_at=approval.expires_at,
    )


def validate_task_template(db: Session, plan: TaskPlan) -> None:
    """Validate plan shape and approval flag before a task can be created."""
    assert_tool_categories_allowed(db, plan)
    decision = PolicyEngine(registry).validate_template(plan, OWNER_PERMISSIONS)
    if plan.requires_approval != decision.requires_approval:
        raise PolicyDeniedError(
            "Plan approval flag does not match tool risk",
            details={"code": "APPROVAL_FLAG_MISMATCH"},
        )
    if not decision.allowed:
        raise PolicyDeniedError(decision.reason, details={"code": "POLICY_DENIED"})


def validate_task_plan(db: Session, task: Task) -> tuple[TaskPlan, PolicyDecision]:
    """Return a task plan only when policy and its approval binding allow it."""
    if not task.plan_json or not task.plan_hash:
        raise ConflictError("Task has no validated plan", code="TASK_PLAN_MISSING")

    plan = TaskPlan.model_validate(task.plan_json)
    assert_automation_allowed(db)
    assert_tool_categories_allowed(db, plan)
    decision = PolicyEngine(registry).evaluate(
        plan,
        OWNER_PERMISSIONS,
        latest_approval(db, task),
    )
    if plan.requires_approval != decision.requires_approval:
        raise PolicyDeniedError(
            "Plan approval flag does not match tool risk",
            details={"code": "APPROVAL_FLAG_MISMATCH"},
        )
    if not decision.allowed:
        raise PolicyDeniedError(decision.reason, details={"code": "POLICY_DENIED"})
    return plan, decision
