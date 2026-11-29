import asyncio
import logging
import time

from app.core.config import get_settings
from app.database.session import SessionLocal
from app.workflows.service import run_due_workflows

logger = logging.getLogger(__name__)

_workflow_task: asyncio.Task[None] | None = None


def run_workflow_cycle() -> dict[str, int]:
    with SessionLocal() as db:
        return run_due_workflows(db)


async def _loop(interval_seconds: int) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await asyncio.to_thread(run_workflow_cycle)
        except Exception:  # noqa: BLE001 - a failed cycle must not kill the worker
            logger.exception("Workflow cycle failed")


def start_worker() -> None:
    global _workflow_task
    settings = get_settings()
    if not settings.workflow_worker_enabled:
        return
    if _workflow_task is not None and not _workflow_task.done():
        return
    _workflow_task = asyncio.create_task(_loop(settings.workflow_poll_seconds))


async def stop_worker() -> None:
    global _workflow_task
    task = _workflow_task
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    finally:
        _workflow_task = None


def run_forever() -> None:
    """Run a standalone worker process for multi-process deployments."""
    settings = get_settings()
    logger.info("Starting BEAST workflow worker")
    while True:
        try:
            result = run_workflow_cycle()
            logger.debug("Workflow cycle completed: %s", result)
        except Exception:  # noqa: BLE001 - keep the standalone worker alive
            logger.exception("Workflow cycle failed")
        time.sleep(settings.workflow_poll_seconds)
