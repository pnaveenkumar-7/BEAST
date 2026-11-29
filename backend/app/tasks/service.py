from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.clock import utcnow
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.ids import new_id
from app.core.security import hash_canonical_object
from app.database.models import AgentJob, Approval, Task, TaskStep
from app.devices.service import execution_context, get_device
from app.domain.enums import TaskStatus, ToolRisk
from app.domain.schemas import TaskPlan
from app.jobs.service import cancel_task_jobs
from app.notifications.service import queue_notification
from app.policy.engine import APPROVAL_REQUIRED_RISKS
from app.tasks.schemas import (
    ApprovalResponse,
    TaskDetailResponse,
    TaskResponse,
    TaskStepResponse,
)
from app.tasks.state_machine import assert_transition
from app.tasks.validation import validate_task_plan, validate_task_template
from app.tools.handlers import execute_tool
from app.workflows.runs import sync_workflow_run


def _task_response_values(task: Task) -> dict[str, Any]:
    risk = ToolRisk(task.risk)
    return {
        "id": task.id,
        "target_device_id": task.target_device_id,
        "status": TaskStatus(task.status),
        "risk": risk,
        "requires_approval": risk in APPROVAL_REQUIRED_RISKS,
        "plan_hash": task.plan_hash or "",
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "request_text": task.request_text,
        "plan_json": task.plan_json,
        "result_json": task.result_json,
    }


def to_response(task: Task) -> TaskResponse:
    return TaskResponse.model_validate(_task_response_values(task))


def to_detail_response(task: Task) -> TaskDetailResponse:
    values = _task_response_values(task)
    values["steps"] = [
        TaskStepResponse(
            id=step.id,
            step_no=step.step_no,
            tool_name=step.tool_name,
            status=step.status,
            result_json=step.result_json,
        )
        for step in sorted(task.steps, key=lambda item: item.step_no)
    ]
    values["approvals"] = [
        ApprovalResponse(
            id=approval.id,
            decision=approval.decision,
            plan_hash=approval.plan_hash,
            approver_id=approval.approver_id,
            expires_at=approval.expires_at,
            decided_at=approval.decided_at,
        )
        for approval in sorted(task.approvals, key=lambda item: item.decided_at)
    ]
    return TaskDetailResponse.model_validate(values)


def get_task(db: Session, owner_id: str, task_id: str) -> Task:
    task = db.scalar(select(Task).where(Task.id == task_id, Task.owner_id == owner_id))
    if task is None:
        raise NotFoundError("Task not found", code="TASK_NOT_FOUND")
    return task


def list_tasks(db: Session, owner_id: str) -> list[Task]:
    return list(
        db.scalars(
            select(Task)
            .where(Task.owner_id == owner_id)
            .order_by(Task.created_at.desc())
        )
    )


def create_task(
    db: Session,
    owner_id: str,
    *,
    request_text: str | None,
    plan: TaskPlan,
    correlation_id: str,
    idempotency_key: str | None = None,
) -> Task:
    get_device(db, owner_id, plan.target_device_id)
    validate_task_template(db, plan)
    plan_hash = hash_canonical_object(plan.model_dump(mode="json"))

    if idempotency_key:
        existing = db.scalar(
            select(Task).where(
                Task.owner_id == owner_id,
                Task.idempotency_key == idempotency_key,
            )
        )
        if existing is not None:
            return existing

    status = (
        TaskStatus.AWAITING_APPROVAL
        if plan.risk in APPROVAL_REQUIRED_RISKS
        else TaskStatus.VALIDATED
    )
    task = Task(
        id=new_id(),
        owner_id=owner_id,
        target_device_id=plan.target_device_id,
        status=status.value,
        request_text=request_text,
        plan_json=plan.model_dump(mode="json"),
        plan_hash=plan_hash,
        risk=plan.risk.value,
        idempotency_key=idempotency_key,
        correlation_id=correlation_id,
    )
    db.add(task)
    db.flush()

    for index, step in enumerate(plan.steps, start=1):
        db.add(
            TaskStep(
                id=new_id(),
                task_id=task.id,
                step_no=index,
                tool_name=step.tool,
                args_json=step.arguments,
                status="CREATED",
            )
        )

    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=plan.target_device_id,
        event_type="TASK_CREATED",
        target=task.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"risk": plan.risk.value, "steps": len(plan.steps)},
    )
    db.commit()
    db.refresh(task)
    return task


def decide_task(
    db: Session,
    task: Task,
    *,
    approver_id: str,
    decision: str,
    expires_in_minutes: int,
    correlation_id: str,
) -> Task:
    if task.owner_id != approver_id:
        raise ForbiddenError("Task belongs to another owner")
    if TaskStatus(task.status) is not TaskStatus.AWAITING_APPROVAL:
        raise ConflictError("Task is not awaiting approval", code="APPROVAL_NOT_PENDING")

    approval = Approval(
        id=new_id(),
        task_id=task.id,
        plan_hash=task.plan_hash or "",
        decision=decision,
        approver_id=approver_id,
        expires_at=utcnow() + timedelta(minutes=expires_in_minutes),
    )
    db.add(approval)

    if decision == "APPROVED":
        assert_transition(TaskStatus.AWAITING_APPROVAL, TaskStatus.QUEUED)
        task.status = TaskStatus.QUEUED.value
        outcome = "APPROVED"
    else:
        assert_transition(TaskStatus.AWAITING_APPROVAL, TaskStatus.CANCELLED)
        task.status = TaskStatus.CANCELLED.value
        outcome = "REJECTED"

    task.updated_at = utcnow()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=approver_id,
        device_id=task.target_device_id,
        event_type="TASK_APPROVAL_DECISION",
        target=task.id,
        outcome=outcome,
        correlation_id=correlation_id,
        details={"decision": decision},
    )
    db.commit()
    db.refresh(task)
    return task


def _advance_to_running(task: Task) -> None:
    current = TaskStatus(task.status)
    if current is TaskStatus.VALIDATED:
        assert_transition(current, TaskStatus.QUEUED)
        task.status = TaskStatus.QUEUED.value
        current = TaskStatus.QUEUED
    if current is TaskStatus.QUEUED:
        assert_transition(current, TaskStatus.DISPATCHED)
        task.status = TaskStatus.DISPATCHED.value
        current = TaskStatus.DISPATCHED
    if current is TaskStatus.DISPATCHED:
        assert_transition(current, TaskStatus.RUNNING)
        task.status = TaskStatus.RUNNING.value


def execute_local_task(db: Session, owner_id: str, task: Task) -> Task:
    if task.owner_id != owner_id:
        raise ForbiddenError("Task belongs to another owner")
    if db.scalar(select(AgentJob).where(AgentJob.task_id == task.id)) is not None:
        raise ConflictError(
            "Task already dispatched to a device agent",
            code="TASK_ALREADY_DISPATCHED",
        )

    plan, decision = validate_task_plan(db, task)

    _advance_to_running(task)
    task.updated_at = utcnow()
    db.commit()

    device = get_device(db, owner_id, plan.target_device_id)
    context = execution_context(db, device)
    steps = list(
        db.scalars(
            select(TaskStep).where(TaskStep.task_id == task.id).order_by(TaskStep.step_no)
        )
    )
    step_results: list[dict[str, Any]] = []
    any_failed = False

    for step, plan_step in zip(steps, plan.steps, strict=True):
        step.status = "RUNNING"
        step.updated_at = utcnow()
        db.commit()
        try:
            result = execute_tool(plan_step.tool, plan_step.arguments, context)
            step.status = "SUCCEEDED"
            step.result_json = result
            if plan_step.tool in {"files.delete", "files.restore"} and isinstance(result, dict):
                record_audit(
                    db,
                    actor_type="SERVER",
                    actor_id=owner_id,
                    device_id=plan.target_device_id,
                    event_type=(
                        "FILE_DELETE_QUARANTINED"
                        if plan_step.tool == "files.delete"
                        else "FILE_RESTORE_COMPLETED"
                    ),
                    target=task.id,
                    outcome="SUCCESS" if result.get("failed") == 0 else "PARTIAL",
                    correlation_id=task.correlation_id,
                    details={
                        "succeeded": result.get("succeeded"),
                        "failed": result.get("failed"),
                        "count": result.get("count"),
                    },
                )
            step_results.append(
                {
                    "step_no": step.step_no,
                    "tool": step.tool_name,
                    "status": "SUCCEEDED",
                    "result": result,
                }
            )
        except Exception as exc:  # noqa: BLE001 - execution failure becomes task result
            any_failed = True
            step.status = "FAILED"
            step.result_json = {"error": str(exc)}
            step_results.append(
                {
                    "step_no": step.step_no,
                    "tool": step.tool_name,
                    "status": "FAILED",
                    "error": str(exc),
                }
            )
        step.updated_at = utcnow()
        db.commit()
        if any_failed:
            break

    final_status = TaskStatus.FAILED if any_failed else TaskStatus.SUCCEEDED
    task.status = final_status.value
    task.updated_at = utcnow()
    task.completed_at = utcnow()
    task.result_json = {
        "status": final_status.value,
        "steps": step_results,
        "policy_risk": decision.risk.value,
    }
    sync_workflow_run(db, task)
    queue_notification(
        db,
        owner_id,
        type="TASK_FAILED" if any_failed else "TASK_SUCCEEDED",
        payload={
            "title": "Task failed" if any_failed else "Task completed",
            "body": f"Task {task.id} finished with status {final_status.value.lower()}.",
            "url": "/dashboard",
            "task_id": task.id,
        },
        source_id=task.id,
    )
    record_audit(
        db,
        actor_type="SERVER",
        actor_id=owner_id,
        device_id=task.target_device_id,
        event_type="TASK_RESULT_RECORDED",
        target=task.id,
        outcome="SUCCESS" if not any_failed else "FAILURE",
        correlation_id=task.correlation_id,
        details={"final_status": final_status.value},
    )
    db.commit()
    db.refresh(task)
    return task


def cancel_task(
    db: Session,
    owner_id: str,
    task: Task,
    *,
    correlation_id: str,
) -> Task:
    """Cancel a task before an agent starts executing it."""
    if task.owner_id != owner_id:
        raise ForbiddenError("Task belongs to another owner")

    current = TaskStatus(task.status)
    cancellable = {
        TaskStatus.CREATED,
        TaskStatus.UNDERSTANDING,
        TaskStatus.PLANNED,
        TaskStatus.VALIDATED,
        TaskStatus.AWAITING_APPROVAL,
        TaskStatus.QUEUED,
        TaskStatus.DISPATCHED,
    }
    if current not in cancellable:
        raise ConflictError(
            "Task can no longer be cancelled; wait for the verified result",
            code="TASK_NOT_CANCELLABLE",
        )

    assert_transition(current, TaskStatus.CANCELLED)
    task.status = TaskStatus.CANCELLED.value
    task.updated_at = utcnow()
    task.completed_at = utcnow()
    sync_workflow_run(db, task)
    cancel_task_jobs(db, task.id, correlation_id=correlation_id)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=task.target_device_id,
        event_type="TASK_CANCELLED",
        target=task.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"previous_status": current.value},
    )
    db.commit()
    db.refresh(task)
    return task
