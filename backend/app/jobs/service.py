from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.controls.service import is_automation_paused, tool_categories_allowed
from app.core.clock import utcnow
from app.core.errors import ConflictError, ForbiddenError, NotFoundError
from app.core.ids import new_id
from app.database.models import AgentJob, Task
from app.domain.enums import TaskStatus
from app.domain.schemas import TaskPlan
from app.notifications.service import queue_notification
from app.tasks.state_machine import assert_transition
from app.tasks.validation import validate_task_plan
from app.workflows.runs import sync_workflow_run


def queue_job(db: Session, task: Task) -> AgentJob:
    existing = db.scalar(select(AgentJob).where(AgentJob.task_id == task.id))
    if existing is not None:
        return existing

    job = AgentJob(
        id=new_id(),
        task_id=task.id,
        device_id=task.target_device_id,  # type: ignore[arg-type]
        status="QUEUED",
        attempts=0,
        payload_json={
            "task_id": task.id,
            "plan": task.plan_json,
            "plan_hash": task.plan_hash,
            "correlation_id": task.correlation_id,
        },
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def dispatch_task(db: Session, owner_id: str, task: Task) -> AgentJob:
    """Validate a queued task and make it available to its enrolled device."""
    if task.owner_id != owner_id:
        raise ForbiddenError("Task belongs to another owner")

    existing = db.scalar(select(AgentJob).where(AgentJob.task_id == task.id))
    if existing is not None:
        return existing

    validate_task_plan(db, task)

    current = TaskStatus(task.status)
    if current is TaskStatus.VALIDATED:
        assert_transition(current, TaskStatus.QUEUED)
        task.status = TaskStatus.QUEUED.value
        current = TaskStatus.QUEUED
    if current is not TaskStatus.QUEUED:
        raise ConflictError("Task is not ready for dispatch", code="TASK_NOT_DISPATCHABLE")

    task.updated_at = utcnow()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=task.target_device_id,
        event_type="TASK_DISPATCHED",
        target=task.id,
        outcome="SUCCESS",
        correlation_id=task.correlation_id,
        details={"mode": "AGENT"},
    )
    job = queue_job(db, task)
    db.refresh(job)
    return job


def cancel_pending_jobs(
    db: Session,
    device_id: str,
    *,
    correlation_id: str = "system",
) -> list[AgentJob]:
    """Cancel undelivered or in-flight jobs when a device is revoked."""
    jobs = list(
        db.scalars(
            select(AgentJob).where(
                AgentJob.device_id == device_id,
                AgentJob.status.in_(["QUEUED", "DISPATCHED", "RUNNING"]),
            )
        )
    )
    for job in jobs:
        job.status = "CANCELLED"
        job.completed_at = utcnow()
        task = db.get(Task, job.task_id)
        if task is not None and TaskStatus(task.status) in {
            TaskStatus.QUEUED,
            TaskStatus.DISPATCHED,
            TaskStatus.RUNNING,
        }:
            task.status = TaskStatus.CANCELLED.value
            task.updated_at = utcnow()
            sync_workflow_run(db, task)
        record_audit(
            db,
            actor_type="SERVER",
            actor_id=None,
            device_id=device_id,
            event_type="JOB_CANCELLED",
            target=job.id,
            outcome="SUCCESS",
            correlation_id=correlation_id,
            details={"task_id": job.task_id},
        )
    db.commit()
    return jobs


def cancel_task_jobs(
    db: Session,
    task_id: str,
    *,
    correlation_id: str = "system",
) -> list[AgentJob]:
    """Cancel jobs that have not completed yet for an owner-cancelled task."""
    jobs = list(
        db.scalars(
            select(AgentJob).where(
                AgentJob.task_id == task_id,
                AgentJob.status.in_(["QUEUED", "DISPATCHED"]),
            )
        )
    )
    for job in jobs:
        job.status = "CANCELLED"
        job.completed_at = utcnow()
        record_audit(
            db,
            actor_type="SERVER",
            actor_id=None,
            device_id=job.device_id,
            event_type="JOB_CANCELLED",
            target=job.id,
            outcome="SUCCESS",
            correlation_id=correlation_id,
            details={"task_id": task_id, "reason": "owner_cancelled"},
        )
    db.commit()
    return jobs


def claim_next_job(db: Session, device_id: str) -> AgentJob | None:
    """Claim the oldest deliverable job unless an emergency control blocks it."""
    if is_automation_paused(db):
        return None

    candidates = list(
        db.scalars(
            select(AgentJob)
            .where(AgentJob.device_id == device_id, AgentJob.status == "QUEUED")
            .order_by(AgentJob.created_at)
        )
    )
    job = None
    for candidate in candidates:
        plan_json = candidate.payload_json.get("plan")
        if not isinstance(plan_json, dict):
            continue
        try:
            allowed = tool_categories_allowed(db, TaskPlan.model_validate(plan_json))
        except Exception:  # noqa: BLE001 - skip malformed jobs, keep the queue moving
            continue
        if allowed:
            job = candidate
            break
    if job is None:
        return None

    job.status = "DISPATCHED"
    job.attempts += 1
    job.dispatched_at = utcnow()

    task = db.get(Task, job.task_id)
    if task is not None and task.status == "QUEUED":
        task.status = "DISPATCHED"
        task.updated_at = utcnow()

    record_audit(
        db,
        actor_type="SERVER",
        actor_id=None,
        device_id=device_id,
        event_type="JOB_DISPATCHED",
        target=job.id,
        outcome="SUCCESS",
        correlation_id=str(job.payload_json.get("correlation_id", "")),
        details={"task_id": job.task_id},
    )
    db.commit()
    db.refresh(job)
    return job


def acknowledge_job(db: Session, device_id: str, job_id: str) -> AgentJob:
    job = db.scalar(
        select(AgentJob).where(AgentJob.id == job_id, AgentJob.device_id == device_id)
    )
    if job is None:
        raise NotFoundError("Job not found", code="JOB_NOT_FOUND")
    if job.status != "DISPATCHED":
        raise ConflictError(
            "Job is not waiting for acknowledgement",
            code="JOB_NOT_ACKNOWLEDGEABLE",
        )
    job.status = "RUNNING"

    task = db.get(Task, job.task_id)
    if task is not None and task.status == "DISPATCHED":
        task.status = "RUNNING"
        task.updated_at = utcnow()

    record_audit(
        db,
        actor_type="AGENT",
        actor_id=device_id,
        device_id=device_id,
        event_type="JOB_ACKNOWLEDGED",
        target=job.id,
        outcome="SUCCESS",
        correlation_id=str(job.payload_json.get("correlation_id", "")),
    )
    db.commit()
    db.refresh(job)
    return job


def complete_job(
    db: Session,
    device_id: str,
    job_id: str,
    *,
    result: dict[str, Any],
    error: str | None = None,
) -> AgentJob:
    job = db.scalar(
        select(AgentJob).where(AgentJob.id == job_id, AgentJob.device_id == device_id)
    )
    if job is None:
        raise NotFoundError("Job not found", code="JOB_NOT_FOUND")
    if job.status != "RUNNING":
        raise ConflictError("Job is not running", code="JOB_NOT_COMPLETABLE")

    failed = bool(result.get("failed")) or bool(error) or result.get("status") == "FAILED"
    job.status = "FAILED" if failed else "SUCCEEDED"
    job.result_json = result
    job.error = error
    job.completed_at = utcnow()

    task = db.get(Task, job.task_id)
    if task is not None:
        task.status = job.status
        task.result_json = result
        task.updated_at = utcnow()
        task.completed_at = utcnow()
        sync_workflow_run(db, task)
        queue_notification(
            db,
            task.owner_id,
            type="TASK_FAILED" if failed else "TASK_SUCCEEDED",
            payload={
                "title": "Task failed" if failed else "Task completed",
                "body": f"Task {task.id} reported {job.status.lower()}.",
                "url": "/dashboard",
                "task_id": task.id,
            },
            source_id=task.id,
        )

    steps = result.get("steps")
    if isinstance(steps, list):
        recovery_tools = {
            step.get("tool")
            for step in steps
            if isinstance(step, dict) and step.get("tool") in {"files.delete", "files.restore"}
        }
        if recovery_tools:
            record_audit(
                db,
                actor_type="AGENT",
                actor_id=device_id,
                device_id=device_id,
                event_type="FILE_RECOVERY_RESULT_RECORDED",
                target=job.id,
                outcome="SUCCESS" if not failed else "FAILURE",
                correlation_id=str(job.payload_json.get("correlation_id", "")),
                details={"tools": sorted(str(tool) for tool in recovery_tools)},
            )

    record_audit(
        db,
        actor_type="AGENT",
        actor_id=device_id,
        device_id=device_id,
        event_type="JOB_RESULT_RECORDED",
        target=job.id,
        outcome="FAILURE" if failed else "SUCCESS",
        correlation_id=str(job.payload_json.get("correlation_id", "")),
        details={"task_id": job.task_id},
    )
    db.commit()
    db.refresh(job)
    return job
