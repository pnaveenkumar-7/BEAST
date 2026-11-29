from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.audit.service import record_audit
from app.controls.service import is_automation_paused, tool_categories_allowed
from app.core.clock import ensure_aware, utcnow
from app.core.errors import NotFoundError, PolicyDeniedError
from app.core.ids import new_id
from app.database.models import ScheduledJob, Task, WorkflowRun
from app.devices.service import get_device
from app.domain.enums import ToolRisk
from app.jobs.service import dispatch_task
from app.policy.engine import PolicyEngine
from app.tasks.service import create_task
from app.tasks.validation import OWNER_PERMISSIONS
from app.tools.registry import registry
from app.workflows.schemas import (
    WorkflowCondition,
    WorkflowCreate,
    WorkflowResponse,
    WorkflowRunResponse,
    WorkflowTemplate,
)

WORKER_CORRELATION_ID = "workflow-worker"
RETRY_DELAY_SECONDS = 300


def _validate_plan(db: Session, owner_id: str, payload: WorkflowCreate) -> None:
    get_device(db, owner_id, payload.plan.target_device_id)
    decision = PolicyEngine(registry).validate_template(payload.plan, OWNER_PERMISSIONS)
    if payload.plan.requires_approval != decision.requires_approval:
        raise PolicyDeniedError(
            "Plan approval flag does not match tool risk",
            details={"code": "APPROVAL_FLAG_MISMATCH"},
        )
    if not decision.allowed:
        raise PolicyDeniedError(decision.reason, details={"code": "POLICY_DENIED"})


def create_workflow(
    db: Session,
    owner_id: str,
    payload: WorkflowCreate,
    *,
    correlation_id: str,
) -> WorkflowResponse:
    _validate_plan(db, owner_id, payload)
    now = utcnow()
    template = WorkflowTemplate(
        name=payload.name,
        plan=payload.plan,
        condition=payload.condition,
        max_runs=payload.max_runs,
        max_retries=payload.max_retries,
        auto_dispatch=payload.auto_dispatch,
    )
    job = ScheduledJob(
        id=new_id(),
        owner_id=owner_id,
        schedule=f"interval:{payload.interval_seconds}",
        task_template=template.model_dump(mode="json"),
        enabled=True,
        next_run_at=ensure_aware(payload.start_at) if payload.start_at else now,
        created_at=now,
    )
    db.add(job)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=payload.plan.target_device_id,
        event_type="WORKFLOW_CREATED",
        target=job.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={
            "interval_seconds": payload.interval_seconds,
            "condition": payload.condition,
            "max_runs": payload.max_runs,
        },
    )
    db.commit()
    db.refresh(job)
    return to_response(db, job)


def _run_tasks(db: Session, workflow_id: str) -> list[Task]:
    return list(
        db.scalars(
            select(Task)
            .where(Task.idempotency_key.like(f"workflow:{workflow_id}:run:%"))
            .order_by(Task.created_at, Task.id)
        )
    )


def _retries_used(tasks: list[Task]) -> int:
    consecutive_failures = 0
    for task in reversed(tasks):
        if task.status != "FAILED":
            break
        consecutive_failures += 1
    return max(0, consecutive_failures - 1)


def to_response(db: Session, job: ScheduledJob) -> WorkflowResponse:
    template = WorkflowTemplate.model_validate(job.task_template)
    tasks = _run_tasks(db, job.id)
    latest = tasks[-1] if tasks else None
    return WorkflowResponse(
        id=job.id,
        name=template.name,
        enabled=job.enabled,
        interval_seconds=_interval_seconds(job),
        condition=template.condition,
        max_runs=template.max_runs,
        max_retries=template.max_retries,
        run_count=len(tasks),
        last_status=latest.status if latest else None,
        last_run_at=ensure_aware(latest.created_at) if latest else None,
        next_run_at=ensure_aware(job.next_run_at) if job.next_run_at else None,
        created_at=ensure_aware(job.created_at),
    )


def _interval_seconds(job: ScheduledJob) -> int:
    if job.schedule.startswith("interval:"):
        try:
            return int(job.schedule.split(":", 1)[1])
        except ValueError:
            pass
    return 3600


def list_workflows(db: Session, owner_id: str) -> list[WorkflowResponse]:
    jobs = list(
        db.scalars(
            select(ScheduledJob)
            .where(ScheduledJob.owner_id == owner_id)
            .order_by(ScheduledJob.created_at.desc())
        )
    )
    return [to_response(db, job) for job in jobs]


def get_workflow(db: Session, owner_id: str, workflow_id: str) -> ScheduledJob:
    job = db.scalar(
        select(ScheduledJob).where(
            ScheduledJob.id == workflow_id, ScheduledJob.owner_id == owner_id
        )
    )
    if job is None:
        raise NotFoundError("Workflow not found", code="WORKFLOW_NOT_FOUND")
    return job


def list_runs(
    db: Session, owner_id: str, workflow_id: str, *, limit: int = 100
) -> list[WorkflowRunResponse]:
    get_workflow(db, owner_id, workflow_id)
    runs = db.scalars(
        select(WorkflowRun)
        .where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.owner_id == owner_id)
        .order_by(WorkflowRun.run_number.desc())
        .limit(limit)
    )
    return [
        WorkflowRunResponse(
            id=run.id,
            workflow_id=run.workflow_id,
            task_id=run.task_id,
            run_number=run.run_number,
            status=run.status,
            correlation_id=run.correlation_id,
            created_at=ensure_aware(run.created_at),
            completed_at=ensure_aware(run.completed_at) if run.completed_at else None,
        )
        for run in runs
    ]


def set_workflow_enabled(
    db: Session,
    owner_id: str,
    workflow_id: str,
    *,
    enabled: bool,
    correlation_id: str,
) -> WorkflowResponse:
    job = get_workflow(db, owner_id, workflow_id)
    job.enabled = enabled
    if enabled and job.next_run_at is None:
        job.next_run_at = utcnow()
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="WORKFLOW_ENABLED" if enabled else "WORKFLOW_DISABLED",
        target=job.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
    )
    db.commit()
    db.refresh(job)
    return to_response(db, job)


def delete_workflow(
    db: Session,
    owner_id: str,
    workflow_id: str,
    *,
    correlation_id: str,
) -> None:
    job = get_workflow(db, owner_id, workflow_id)
    record_audit(
        db,
        actor_type="OWNER",
        actor_id=owner_id,
        device_id=None,
        event_type="WORKFLOW_DELETED",
        target=job.id,
        outcome="SUCCESS",
        correlation_id=correlation_id,
        details={"generated_tasks_kept": True},
    )
    db.delete(job)
    db.commit()


def _condition_allows(
    condition: WorkflowCondition,
    last_status: str | None,
    retries_used: int,
    max_retries: int,
) -> bool:
    if condition == "ALWAYS":
        return True
    if last_status is None:
        return True
    if condition == "ON_SUCCESS":
        return last_status == "SUCCEEDED"
    return last_status == "FAILED" and retries_used < max_retries


def _disable_with_audit(
    db: Session,
    job: ScheduledJob,
    *,
    event_type: str,
    reason: str,
) -> None:
    job.enabled = False
    job.next_run_at = utcnow()
    record_audit(
        db,
        actor_type="SERVER",
        actor_id=job.owner_id,
        device_id=None,
        event_type=event_type,
        target=job.id,
        outcome="FAILURE",
        correlation_id=WORKER_CORRELATION_ID,
        details={"reason": reason[:200]},
    )


def run_due_workflows(db: Session, *, now: datetime | None = None) -> dict[str, int]:
    current = ensure_aware(now) if now else utcnow()
    jobs = list(
        db.scalars(
            select(ScheduledJob).where(
                ScheduledJob.enabled.is_(True),
                ScheduledJob.next_run_at.is_not(None),
                ScheduledJob.next_run_at <= current,
            )
        )
    )
    summary = {"evaluated": 0, "created": 0, "skipped": 0, "disabled": 0}

    if is_automation_paused(db):
        for job in jobs:
            job.next_run_at = current + timedelta(seconds=_interval_seconds(job))
        summary["evaluated"] = len(jobs)
        summary["skipped"] = len(jobs)
        db.commit()
        return summary

    for job in jobs:
        summary["evaluated"] += 1
        try:
            template = WorkflowTemplate.model_validate(job.task_template)
            tasks = _run_tasks(db, job.id)
            run_count = len(tasks)
            interval = _interval_seconds(job)
            if not tool_categories_allowed(db, template.plan):
                job.next_run_at = current + timedelta(seconds=interval)
                summary["skipped"] += 1
                continue
            if run_count >= template.max_runs:
                _disable_with_audit(
                    db, job, event_type="WORKFLOW_COMPLETED", reason="max_runs_reached"
                )
                summary["disabled"] += 1
                continue

            latest = tasks[-1] if tasks else None
            last_status = latest.status if latest else None
            retries = _retries_used(tasks)
            if not _condition_allows(
                template.condition, last_status, retries, template.max_retries
            ):
                job.next_run_at = current + timedelta(seconds=interval)
                summary["skipped"] += 1
                continue

            idempotency_key = f"workflow:{job.id}:run:{run_count + 1}"
            existing = db.scalar(select(Task).where(Task.idempotency_key == idempotency_key))
            if existing is not None:
                job.next_run_at = current + timedelta(seconds=interval)
                summary["skipped"] += 1
                continue

            task = create_task(
                db,
                job.owner_id,
                request_text=f"Workflow: {template.name}",
                plan=template.plan,
                correlation_id=f"workflow:{job.id}",
                idempotency_key=idempotency_key,
            )
            run = WorkflowRun(
                id=new_id(),
                workflow_id=job.id,
                owner_id=job.owner_id,
                task_id=task.id,
                run_number=run_count + 1,
                status=task.status,
                correlation_id=f"workflow:{job.id}",
            )
            db.add(run)
            if template.auto_dispatch and template.plan.risk is ToolRisk.READ_ONLY:
                dispatch_task(db, job.owner_id, task)
            record_audit(
                db,
                actor_type="SERVER",
                actor_id=job.owner_id,
                device_id=template.plan.target_device_id,
                event_type="WORKFLOW_RUN_CREATED",
                target=task.id,
                outcome="SUCCESS",
                correlation_id=run.correlation_id,
                details={"workflow_id": job.id, "run": run.run_number},
            )
            delay = (
                RETRY_DELAY_SECONDS
                if last_status == "FAILED" and template.condition == "ON_FAILURE"
                else interval
            )
            job.next_run_at = current + timedelta(seconds=delay)
            summary["created"] += 1
        except Exception as exc:  # noqa: BLE001 - one bad workflow must not stop the cycle
            _disable_with_audit(
                db, job, event_type="WORKFLOW_DISABLED", reason=f"{type(exc).__name__}: {exc}"
            )
            summary["disabled"] += 1

    db.commit()
    return summary


def count_due_workflows(
    db: Session,
    *,
    owner_id: str | None = None,
    now: datetime | None = None,
) -> int:
    current = ensure_aware(now) if now else utcnow()
    statement = select(func.count()).select_from(ScheduledJob).where(
        ScheduledJob.enabled.is_(True),
        ScheduledJob.next_run_at.is_not(None),
        ScheduledJob.next_run_at <= current,
    )
    if owner_id is not None:
        statement = statement.where(ScheduledJob.owner_id == owner_id)
    return int(db.scalar(statement) or 0)
