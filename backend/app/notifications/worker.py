import asyncio
import logging
import time

from app.core.config import get_settings
from app.notifications.service import run_notification_cycle

logger = logging.getLogger(__name__)

_notification_task: asyncio.Task[None] | None = None


async def _loop(interval_seconds: int) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            await asyncio.to_thread(run_notification_cycle)
        except Exception:  # noqa: BLE001 - a failed cycle must not kill the worker
            logger.exception("Notification cycle failed")


def start_worker() -> None:
    global _notification_task
    settings = get_settings()
    if not settings.notification_worker_enabled:
        return
    if _notification_task is not None and not _notification_task.done():
        return
    _notification_task = asyncio.create_task(_loop(settings.notification_poll_seconds))


async def stop_worker() -> None:
    global _notification_task
    task = _notification_task
    if task is None:
        return
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass
    finally:
        _notification_task = None


def run_forever() -> None:
    """Run a standalone worker process for multi-process deployments."""
    settings = get_settings()
    logger.info("Starting BEAST notification worker")
    while True:
        try:
            result = run_notification_cycle()
            logger.debug("Notification cycle completed: %s", result)
        except Exception:  # noqa: BLE001 - keep the standalone worker alive
            logger.exception("Notification cycle failed")
        time.sleep(settings.notification_poll_seconds)
