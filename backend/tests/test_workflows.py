from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user
from app.core.clock import utcnow
from app.database.models import AgentJob, AuditEvent, ScheduledJob, Task
from app.workflows.service import run_due_workflows


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_device(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/devices",
        headers=headers,
        json={"name": "Acer", "os": "Windows"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def read_plan(device_id: str) -> dict[str, object]:
    return {
        "target_device_id": device_id,
        "steps": [{"tool": "system.metrics", "arguments": {}}],
        "risk": "READ_ONLY",
        "requires_approval": False,
    }


def schedule(
    client: TestClient,
    headers: dict[str, str],
    device_id: str,
    *,
    condition: str = "ALWAYS",
    auto_dispatch: bool = True,
    max_retries: int = 0,
    max_runs: int = 10,
) -> str:
    response = client.post(
        "/api/v1/workflows",
        headers=headers,
        json={
            "name": "Status check",
            "plan": read_plan(device_id),
            "interval_seconds": 60,
            "max_runs": max_runs,
            "max_retries": max_retries,
            "condition": condition,
            "auto_dispatch": auto_dispatch,
            "start_at": (utcnow() - timedelta(seconds=1)).isoformat(),
        },
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def make_due(db: Session, workflow_id: str) -> None:
    workflow = db.get(ScheduledJob, workflow_id)
    assert workflow is not None
    workflow.next_run_at = utcnow() - timedelta(seconds=1)
    db.commit()


def workflow_tasks(db: Session, workflow_id: str) -> list[Task]:
    return list(
        db.query(Task)
        .filter(Task.idempotency_key.like(f"workflow:{workflow_id}:run:%"))
        .order_by(Task.created_at, Task.id)
    )


def test_workflows_require_owner_session(client: TestClient) -> None:
    assert client.get("/api/v1/workflows").status_code == 401
    assert client.post("/api/v1/workflows", json={}).status_code == 401


def test_workflow_api_is_owner_scoped(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    workflow_id = schedule(client, auth_headers, device_id)

    listed = client.get("/api/v1/workflows", headers=auth_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["name"] == "Status check"
    assert listed.json()[0]["enabled"] is True
    assert listed.json()[0]["condition"] == "ALWAYS"

    detail = client.get(f"/api/v1/workflows/{workflow_id}", headers=auth_headers)
    assert detail.status_code == 200

    with session_factory() as db:
        create_user(db, "other", "correct-horse-battery-staple")

    other_login = client.post(
        "/api/v1/auth/login",
        json={"username": "other", "password": "correct-horse-battery-staple"},
    )
    other_headers = {"Authorization": f"Bearer {other_login.json()['access_token']}"}
    assert client.get("/api/v1/workflows", headers=other_headers).json() == []
    assert client.get(f"/api/v1/workflows/{workflow_id}", headers=other_headers).status_code == 404

    disabled = client.post(
        f"/api/v1/workflows/{workflow_id}/disable", headers=auth_headers
    )
    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert client.delete(
        f"/api/v1/workflows/{workflow_id}", headers=auth_headers
    ).status_code == 204
    assert client.get("/api/v1/workflows", headers=auth_headers).json() == []


def test_due_workflow_creates_dispatched_tasks_and_stops_at_max_runs(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    workflow_id = schedule(client, auth_headers, device_id, max_runs=2)

    with session_factory() as db:
        assert run_due_workflows(db) == {
            "evaluated": 1,
            "created": 1,
            "skipped": 0,
            "disabled": 0,
        }
        tasks = workflow_tasks(db, workflow_id)
        assert len(tasks) == 1
        assert tasks[0].status == "QUEUED"
        assert db.query(AgentJob).filter(AgentJob.task_id == tasks[0].id).one().status == "QUEUED"
        audit = (
            db.query(AuditEvent)
            .filter(AuditEvent.event_type == "WORKFLOW_RUN_CREATED")
            .one()
        )
        assert audit.target == tasks[0].id
        make_due(db, workflow_id)

    with session_factory() as db:
        assert run_due_workflows(db)["created"] == 1
        assert len(workflow_tasks(db, workflow_id)) == 2
        make_due(db, workflow_id)

    with session_factory() as db:
        summary = run_due_workflows(db)
        assert summary["created"] == 0
        assert summary["disabled"] == 1
        assert len(workflow_tasks(db, workflow_id)) == 2
        workflow = db.get(ScheduledJob, workflow_id)
        assert workflow is not None
        assert workflow.enabled is False


def test_condition_and_retry_limit_are_enforced(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    workflow_id = schedule(
        client,
        auth_headers,
        device_id,
        condition="ON_FAILURE",
        auto_dispatch=False,
        max_retries=1,
    )

    with session_factory() as db:
        assert run_due_workflows(db)["created"] == 1
        first = workflow_tasks(db, workflow_id)[0]
        first.status = "FAILED"
        make_due(db, workflow_id)

    with session_factory() as db:
        assert run_due_workflows(db)["created"] == 1
        tasks = workflow_tasks(db, workflow_id)
        assert len(tasks) == 2
        tasks[1].status = "FAILED"
        make_due(db, workflow_id)

    with session_factory() as db:
        summary = run_due_workflows(db)
        assert summary["created"] == 0
        assert summary["skipped"] == 1
        assert len(workflow_tasks(db, workflow_id)) == 2


def test_change_plan_workflow_stays_awaiting_approval(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    response = client.post(
        "/api/v1/workflows",
        headers=auth_headers,
        json={
            "name": "Create folder",
            "plan": {
                "target_device_id": device_id,
                "steps": [
                    {
                        "tool": "files.create_folder",
                        "arguments": {"path": "archive/reports"},
                    }
                ],
                "risk": "LOW_IMPACT_CHANGE",
                "requires_approval": True,
            },
            "interval_seconds": 60,
            "auto_dispatch": True,
            "start_at": (utcnow() - timedelta(seconds=1)).isoformat(),
        },
    )
    assert response.status_code == 201
    workflow_id = response.json()["id"]

    with session_factory() as db:
        assert run_due_workflows(db)["created"] == 1
        task = workflow_tasks(db, workflow_id)[0]
        assert task.status == "AWAITING_APPROVAL"
        assert db.query(AgentJob).filter(AgentJob.task_id == task.id).first() is None


def test_invalid_workflow_plan_is_rejected_before_scheduling(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    device_id = create_device(client, auth_headers)
    plan = read_plan(device_id)
    plan["risk"] = "LOW_IMPACT_CHANGE"
    response = client.post(
        "/api/v1/workflows",
        headers=auth_headers,
        json={"name": "Invalid", "plan": plan},
    )
    assert response.status_code == 403
    assert response.json()["code"] == "POLICY_DENIED"
