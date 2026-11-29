from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.clock import utcnow
from app.database.models import Task, WorkflowRun

TRACKED_STATUSES = {
    "RUNNING",
    "SUCCEEDED",
    "FAILED",
    "CANCELLED",
    "TIMED_OUT",
    "INTERRUPTED",
    "RESULT_RECORDED",
}
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "CANCELLED", "TIMED_OUT", "RESULT_RECORDED"}


def sync_workflow_run(db: Session, task: Task) -> WorkflowRun | None:
    """Mirror a verified task state onto its workflow run without inventing success."""
    run = db.scalar(
        select(WorkflowRun)
        .where(WorkflowRun.task_id == task.id)
        .order_by(WorkflowRun.created_at.desc(), WorkflowRun.run_number.desc())
    )
    if run is None or task.status not in TRACKED_STATUSES:
        return run
    if run.status in TERMINAL_STATUSES and task.status not in TERMINAL_STATUSES:
        return run
    if run.status != task.status:
        run.status = task.status
        if task.status in TERMINAL_STATUSES:
            run.completed_at = utcnow()
        db.flush()
    return run
