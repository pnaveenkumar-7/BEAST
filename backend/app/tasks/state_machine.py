from app.core.errors import InvalidStateTransitionError
from app.domain.enums import TaskStatus

TERMINAL_STATUSES = {
    TaskStatus.SUCCEEDED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.TIMED_OUT,
}

ALLOWED_TRANSITIONS: dict[TaskStatus, set[TaskStatus]] = {
    TaskStatus.CREATED: {TaskStatus.UNDERSTANDING, TaskStatus.CANCELLED},
    TaskStatus.UNDERSTANDING: {TaskStatus.PLANNED, TaskStatus.CANCELLED},
    TaskStatus.PLANNED: {TaskStatus.VALIDATED, TaskStatus.CANCELLED},
    TaskStatus.VALIDATED: {
        TaskStatus.AWAITING_APPROVAL,
        TaskStatus.QUEUED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.AWAITING_APPROVAL: {TaskStatus.QUEUED, TaskStatus.CANCELLED},
    TaskStatus.QUEUED: {TaskStatus.DISPATCHED, TaskStatus.CANCELLED},
    TaskStatus.DISPATCHED: {
        TaskStatus.RUNNING,
        TaskStatus.INTERRUPTED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
    },
    TaskStatus.RUNNING: {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.TIMED_OUT,
        TaskStatus.INTERRUPTED,
    },
    TaskStatus.SUCCEEDED: {TaskStatus.RESULT_RECORDED},
    TaskStatus.FAILED: {TaskStatus.RESULT_RECORDED},
    TaskStatus.CANCELLED: {TaskStatus.RESULT_RECORDED},
    TaskStatus.TIMED_OUT: {TaskStatus.RESULT_RECORDED},
    TaskStatus.INTERRUPTED: {
        TaskStatus.QUEUED,
        TaskStatus.FAILED,
        TaskStatus.CANCELLED,
        TaskStatus.RESULT_RECORDED,
    },
    TaskStatus.RESULT_RECORDED: set(),
}


def assert_transition(current: TaskStatus, next_status: TaskStatus) -> None:
    if next_status not in ALLOWED_TRANSITIONS[current]:
        raise InvalidStateTransitionError(
            f"Cannot transition from {current.value} to {next_status.value}"
        )
