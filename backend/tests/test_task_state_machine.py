import pytest

from app.core.errors import InvalidStateTransitionError
from app.domain.enums import TaskStatus
from app.tasks.state_machine import assert_transition


def test_valid_approval_path() -> None:
    assert_transition(TaskStatus.CREATED, TaskStatus.UNDERSTANDING)
    assert_transition(TaskStatus.UNDERSTANDING, TaskStatus.PLANNED)
    assert_transition(TaskStatus.PLANNED, TaskStatus.VALIDATED)
    assert_transition(TaskStatus.VALIDATED, TaskStatus.AWAITING_APPROVAL)
    assert_transition(TaskStatus.AWAITING_APPROVAL, TaskStatus.QUEUED)
    assert_transition(TaskStatus.QUEUED, TaskStatus.DISPATCHED)
    assert_transition(TaskStatus.DISPATCHED, TaskStatus.RUNNING)
    assert_transition(TaskStatus.RUNNING, TaskStatus.SUCCEEDED)
    assert_transition(TaskStatus.SUCCEEDED, TaskStatus.RESULT_RECORDED)


def test_invalid_skip_is_rejected() -> None:
    with pytest.raises(InvalidStateTransitionError):
        assert_transition(TaskStatus.CREATED, TaskStatus.SUCCEEDED)


def test_interrupted_work_requires_reconciliation() -> None:
    assert_transition(TaskStatus.RUNNING, TaskStatus.INTERRUPTED)
    assert_transition(TaskStatus.INTERRUPTED, TaskStatus.QUEUED)
    with pytest.raises(InvalidStateTransitionError):
        assert_transition(TaskStatus.INTERRUPTED, TaskStatus.SUCCEEDED)
