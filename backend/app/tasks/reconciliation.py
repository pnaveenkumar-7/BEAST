from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.core.clock import ensure_aware, utcnow
from app.core.config import get_settings
from app.core.errors import ConflictError
from app.database.models import AgentJob, Task
from app.domain.enums import TaskStatus
from app.tasks.schemas import TaskReconciliationResponse
from app.tasks.state_machine import assert_transition
from app.workflows.runs import sync_workflow_run

ACTIVE_JOB_STATUSES = {"QUEUED", "DISPATCHED", "RUNNING"}
VERIFIED_JOB_STATUSES = {"SUCCEEDED", "FAILED"}


def _job_evidence(job: AgentJob | None) -> dict[str, Any]:
    if job is None:
        return {"job": "missing"}
    timestamp = job.dispatched_at or job.created_at
    return {
        "job_id": job.id,
        "job_status": job.status,
        "job_attempts": job.attempts,
        "job_last_activity": ensure_aware(timestamp).isoformat(),
    }


def _is_stale(job: AgentJob | None, now: datetime, stale_after: timedelta) -> bool:
    if job is None:
        return False
    timestamp = job.dispatched_at or job.created_at
    return ensure_aware(timestamp) + stale_after <= now


def reconcile_task(
    db: Session,
    owner_id: str,
    task: Task,
    *,
    correlation_id: str,
    now: datetime | None = None,
    stale_after_minutes: int | None = None,
) -> TaskReconciliationResponse:
    """Derive task state from server-held job evidence, never from assumptions."""
    if task.owner_id != owner_id:
        raise ConflictError("Task belongs to another owner", code="TASK_OWNER_MISMATCH")

    current_time = ensure_aware(now) if now else utcnow()
    stale_minutes = (
        stale_after_minutes
        if stale_after_minutes is not None
        else get_settings().task_stale_minutes
    )
    stale_after = timedelta(minutes=stale_minutes)
    previous_status = TaskStatus(task.status)
    job = db.scalar(
        select(AgentJob).where(AgentJob.task_id == task.id).order_by(AgentJob.created_at.desc())
    )
    evidence = _job_evidence(job)
    action = "NO_CHANGE"
    next_status: TaskStatus | None = None
    apply_result = False

    if previous_status in {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
        TaskStatus.RESULT_RECORDED,
    }:
        evidence["reason"] = "task_already_terminal"
    elif job is None:
        if previous_status is TaskStatus.QUEUED:
            next_status = TaskStatus.CANCELLED
            action = "CANCELLED_NO_JOB"
        elif previous_status in {TaskStatus.DISPATCHED, TaskStatus.RUNNING}:
            next_status = TaskStatus.INTERRUPTED
            action = "INTERRUPTED_NO_JOB"
        else:
            evidence["reason"] = "no_reconciliation_rule"
    elif job.status in VERIFIED_JOB_STATUSES:
        evidence["reason"] = "verified_job_result"
        if previous_status is TaskStatus.INTERRUPTED:
            next_status = TaskStatus.RESULT_RECORDED
            action = "RESULT_RECORDED_RECOVERED"
            apply_result = True
        elif previous_status in {TaskStatus.DISPATCHED, TaskStatus.RUNNING}:
            next_status = TaskStatus.SUCCEEDED if job.status == "SUCCEEDED" else TaskStatus.FAILED
            action = "VERIFIED_RESULT_APPLIED"
            apply_result = True
        else:
            evidence["reason"] = "task_not_ready_for_job_result"
    elif job.status == "CANCELLED":
        if previous_status is TaskStatus.QUEUED:
            next_status = TaskStatus.CANCELLED
            action = "CANCELLED_JOB"
        elif previous_status in {TaskStatus.DISPATCHED, TaskStatus.RUNNING}:
            next_status = TaskStatus.INTERRUPTED
            action = "INTERRUPTED_JOB_CANCELLED"
        else:
            evidence["reason"] = "no_reconciliation_rule"
    elif previous_status in {TaskStatus.DISPATCHED, TaskStatus.RUNNING}:
        if job.status == "QUEUED":
            evidence["reason"] = "job_not_started"
            next_status = TaskStatus.INTERRUPTED
            action = "INTERRUPTED_JOB_NOT_STARTED"
            job.status = "CANCELLED"
            job.completed_at = current_time
        elif _is_stale(job, current_time, stale_after):
            evidence["reason"] = "job_stale"
            next_status = TaskStatus.INTERRUPTED
            action = "INTERRUPTED_STALE_JOB"
            job.status = "CANCELLED"
            job.completed_at = current_time
    else:
        evidence["reason"] = "no_reconciliation_rule"

    if next_status is not None:
        assert_transition(previous_status, next_status)
        task.status = next_status.value
        task.updated_at = current_time
        if apply_result:
            assert job is not None
            task.result_json = job.result_json or {
                "status": job.status,
                "reconciled": True,
            }
        if next_status in {
            TaskStatus.SUCCEEDED,
            TaskStatus.FAILED,
            TaskStatus.CANCELLED,
            TaskStatus.TIMED_OUT,
            TaskStatus.RESULT_RECORDED,
            TaskStatus.INTERRUPTED,
        }:
            task.completed_at = current_time
        sync_workflow_run(db, task)

    record_audit(
        db,
        actor_type="OWNER" if correlation_id != "reconciliation-worker" else "SERVER",
        actor_id=owner_id,
        device_id=task.target_device_id,
        event_type="TASK_RECONCILED",
        target=task.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={
            "action": action,
            "previous_status": previous_status.value,
            "status": task.status,
            "job_status": job.status if job else None,
            "reason": evidence.get("reason"),
        },
    )
    db.commit()
    db.refresh(task)
    return TaskReconciliationResponse(
        task_id=task.id,
        previous_status=previous_status.value,
        status=task.status,
        action=action,
        details=evidence,
    )
