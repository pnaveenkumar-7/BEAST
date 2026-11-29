from datetime import timedelta
from pathlib import Path
from typing import Any

import psutil
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.controls.service import get_control_state
from app.core.clock import ensure_aware, utcnow
from app.core.config import get_settings
from app.database.models import (
    AgentJob,
    AuditEvent,
    Device,
    Notification,
    Reminder,
    ScheduledJob,
    Task,
)
from app.notifications.service import get_notification_config
from app.recovery.service import latest_backup_age
from app.workflows.service import count_due_workflows

ONLINE_WINDOW = timedelta(minutes=5)
STALE_JOB_SECONDS = 600
MAX_BACKUP_AGE_SECONDS = 86_400


def _count(db: Session, statement: Any) -> int:
    return int(db.scalar(statement) or 0)


def collect_diagnostics(db: Session, owner_id: str) -> dict[str, object]:
    now = utcnow()
    settings = get_settings()
    active_job_statuses = ("QUEUED", "DISPATCHED", "RUNNING")

    status_rows = db.execute(
        select(Device.status, func.count())
        .where(Device.owner_id == owner_id)
        .group_by(Device.status)
    ).all()
    device_statuses = {str(status): int(count) for status, count in status_rows}
    online_devices = _count(
        db,
        select(func.count())
        .select_from(Device)
        .where(
            Device.owner_id == owner_id,
            Device.last_seen_at.is_not(None),
            Device.last_seen_at >= now - ONLINE_WINDOW,
        ),
    )

    active_jobs = _count(
        db,
        select(func.count())
        .select_from(AgentJob)
        .join(Task, AgentJob.task_id == Task.id)
        .where(Task.owner_id == owner_id, AgentJob.status.in_(active_job_statuses)),
    )
    oldest = db.scalar(
        select(AgentJob.created_at)
        .join(Task, AgentJob.task_id == Task.id)
        .where(Task.owner_id == owner_id, AgentJob.status.in_(active_job_statuses))
        .order_by(AgentJob.created_at)
        .limit(1)
    )
    oldest_job_age = (
        max(0, int((now - ensure_aware(oldest)).total_seconds())) if oldest else 0
    )

    due_reminders = _count(
        db,
        select(func.count())
        .select_from(Reminder)
        .where(
            Reminder.owner_id == owner_id,
            Reminder.status == "PENDING",
            Reminder.due_at <= now,
        ),
    )
    unread_notifications = _count(
        db,
        select(func.count())
        .select_from(Notification)
        .where(Notification.owner_id == owner_id, Notification.read_at.is_(None)),
    )
    pending_pushes = _count(
        db,
        select(func.count())
        .select_from(Notification)
        .where(Notification.owner_id == owner_id, Notification.push_status == "PENDING"),
    )
    recent_audits = _count(
        db,
        select(func.count())
        .select_from(AuditEvent)
        .where(
            AuditEvent.actor_id == owner_id,
            AuditEvent.created_at >= now - timedelta(hours=24),
        ),
    )

    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.cwd().anchor))
    backup_age = latest_backup_age()
    notification_config = get_notification_config()
    control_state = get_control_state(db)

    warnings: list[str] = []
    if control_state.automation_paused:
        warnings.append("Automation is paused by an emergency control")
    if oldest_job_age > STALE_JOB_SECONDS:
        warnings.append("An active agent job is older than ten minutes")
    if backup_age is None or backup_age > MAX_BACKUP_AGE_SECONDS:
        warnings.append("No recent verified database backup was found")
    if disk.percent >= 90:
        warnings.append("Server disk usage is above 90 percent")
    if sum(device_statuses.values()) > 0 and online_devices == 0:
        warnings.append("No enrolled device has checked in recently")

    return {
        "status": "degraded" if warnings else "ok",
        "timestamp": now,
        "environment": settings.environment,
        "server": {
            "cpu_count": psutil.cpu_count(logical=True) or 0,
            "cpu_percent": round(psutil.cpu_percent(interval=0.1), 1),
            "memory_percent": round(memory.percent, 1),
            "memory_available_bytes": memory.available,
            "disk_percent": round(disk.percent, 1),
            "disk_free_bytes": disk.free,
        },
        "devices": {
            "total": sum(device_statuses.values()),
            "online": online_devices,
            "by_status": device_statuses,
        },
        "jobs": {"active": active_jobs, "oldest_active_age_seconds": oldest_job_age},
        "reminders": {"due_pending": due_reminders},
        "notifications": {
            "unread": unread_notifications,
            "pending_push": pending_pushes,
            "web_push_enabled": notification_config.web_push_enabled,
            "worker_enabled": settings.notification_worker_enabled,
            "poll_seconds": settings.notification_poll_seconds,
        },
        "backup": {"age_seconds": backup_age, "retention": settings.backup_retention_count},
        "workflows": {
            "total": _count(
                db,
                select(func.count())
                .select_from(ScheduledJob)
                .where(ScheduledJob.owner_id == owner_id),
            ),
            "enabled": _count(
                db,
                select(func.count())
                .select_from(ScheduledJob)
                .where(
                    ScheduledJob.owner_id == owner_id,
                    ScheduledJob.enabled.is_(True),
                ),
            ),
            "due": count_due_workflows(db, owner_id=owner_id),
            "worker_enabled": settings.workflow_worker_enabled,
            "poll_seconds": settings.workflow_poll_seconds,
        },
        "controls": {
            "automation_paused": control_state.automation_paused,
            "disabled_tool_categories": list(control_state.disabled_tool_categories),
            "updated_at": control_state.updated_at,
        },
        "audit_events_24h": recent_audits,
        "warnings": warnings,
    }
