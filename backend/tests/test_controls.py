from datetime import timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utcnow
from app.database.models import AuditEvent, ScheduledJob, Task
from app.jobs.service import claim_next_job
from app.workflows.service import run_due_workflows


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def put_controls(
    client: TestClient, headers: dict[str, str], payload: dict[str, Any]
) -> Any:
    return client.put("/api/v1/system/controls", headers=headers, json=payload)


def create_device(client: TestClient, headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/devices",
        headers=headers,
        json={"name": "Acer", "os": "Windows"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def read_only_plan(device_id: str, tool: str = "system.metrics") -> dict[str, Any]:
    return {
        "target_device_id": device_id,
        "steps": [{"tool": tool, "arguments": {}}],
        "risk": "READ_ONLY",
        "requires_approval": False,
    }


def create_read_only_task(
    client: TestClient, headers: dict[str, str], device_id: str, tool: str = "system.metrics"
) -> str:
    response = client.post(
        "/api/v1/tasks",
        headers=headers,
        json={"plan": read_only_plan(device_id, tool)},
    )
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def make_due(db: Session, workflow_id: str) -> None:
    workflow = db.get(ScheduledJob, workflow_id)
    assert workflow is not None
    workflow.next_run_at = utcnow() - timedelta(seconds=1)
    db.commit()


def test_controls_require_owner_session(client: TestClient, owner: None) -> None:
    assert client.get("/api/v1/system/controls").status_code == 401
    assert client.put("/api/v1/system/controls", json={}).status_code == 401


def test_global_pause_blocks_dispatch_execution_and_job_claims(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    task_id = create_read_only_task(client, auth_headers, device_id)

    initial = client.get("/api/v1/system/controls", headers=auth_headers)
    assert initial.status_code == 200
    assert initial.json()["automation_paused"] is False
    assert "files" in initial.json()["available_categories"]
    assert "system" in initial.json()["available_categories"]

    paused = put_controls(client, auth_headers, {"automation_paused": True})
    assert paused.status_code == 200
    assert paused.json()["automation_paused"] is True

    dispatch = client.post(f"/api/v1/tasks/{task_id}/dispatch", headers=auth_headers)
    assert dispatch.status_code == 409
    assert dispatch.json()["code"] == "AUTOMATION_PAUSED"
    execute = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert execute.status_code == 409
    assert execute.json()["code"] == "AUTOMATION_PAUSED"

    with session_factory() as db:
        assert claim_next_job(db, device_id) is None
        assert db.query(Task).filter(Task.id == task_id).one().status == "VALIDATED"

    resumed = put_controls(client, auth_headers, {"automation_paused": False})
    assert resumed.json()["automation_paused"] is False
    assert client.post(
        f"/api/v1/tasks/{task_id}/dispatch", headers=auth_headers
    ).status_code == 200
    with session_factory() as db:
        assert claim_next_job(db, device_id) is not None
        audits = (
            db.query(AuditEvent)
            .filter(AuditEvent.event_type == "CONTROLS_UPDATED")
            .count()
        )
        assert audits == 2


def test_tool_category_disable_blocks_new_and_queued_plans(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    device_id = create_device(client, auth_headers)
    existing = create_read_only_task(client, auth_headers, device_id, tool="files.list")

    disabled = put_controls(
        client, auth_headers, {"disabled_tool_categories": ["FILES"]}
    )
    assert disabled.status_code == 200
    assert disabled.json()["disabled_tool_categories"] == ["files"]

    blocked = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={"plan": read_only_plan(device_id, tool="files.list")},
    )
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "TOOL_CATEGORY_DISABLED"

    queued_dispatch = client.post(
        f"/api/v1/tasks/{existing}/dispatch", headers=auth_headers
    )
    assert queued_dispatch.status_code == 403
    assert queued_dispatch.json()["code"] == "TOOL_CATEGORY_DISABLED"

    allowed = create_read_only_task(client, auth_headers, device_id)
    assert client.post(
        f"/api/v1/tasks/{allowed}/dispatch", headers=auth_headers
    ).status_code == 200

    unknown = put_controls(client, auth_headers, {"disabled_tool_categories": ["nope"]})
    assert unknown.status_code == 403
    assert unknown.json()["code"] == "UNKNOWN_TOOL_CATEGORY"

    cleared = put_controls(client, auth_headers, {"disabled_tool_categories": []})
    assert cleared.json()["disabled_tool_categories"] == []
    recreated = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={"plan": read_only_plan(device_id, tool="files.list")},
    )
    assert recreated.status_code == 201


def test_paused_and_disabled_workflows_are_skipped_without_new_tasks(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device_id = create_device(client, auth_headers)
    created = client.post(
        "/api/v1/workflows",
        headers=auth_headers,
        json={
            "name": "Status check",
            "plan": read_only_plan(device_id),
            "interval_seconds": 60,
            "start_at": (utcnow() - timedelta(seconds=1)).isoformat(),
        },
    )
    assert created.status_code == 201

    assert put_controls(
        client, auth_headers, {"disabled_tool_categories": ["system"]}
    ).status_code == 200
    with session_factory() as db:
        skipped = run_due_workflows(db)
        assert skipped == {"evaluated": 1, "created": 0, "skipped": 1, "disabled": 0}
        assert db.query(Task).count() == 0

    assert put_controls(
        client, auth_headers, {"disabled_tool_categories": [], "automation_paused": True}
    ).status_code == 200
    with session_factory() as db:
        make_due(db, created.json()["id"])
        paused = run_due_workflows(db)
        assert paused == {"evaluated": 1, "created": 0, "skipped": 1, "disabled": 0}
        assert db.query(Task).count() == 0

    assert put_controls(client, auth_headers, {"automation_paused": False}).status_code == 200
    with session_factory() as db:
        make_due(db, created.json()["id"])
        assert run_due_workflows(db)["created"] == 1
        assert db.query(Task).count() == 1


def test_diagnostics_reports_control_state(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    healthy = client.get("/api/v1/system/diagnostics", headers=auth_headers)
    assert healthy.status_code == 200
    assert healthy.json()["controls"]["automation_paused"] is False

    assert put_controls(client, auth_headers, {"automation_paused": True}).status_code == 200
    paused = client.get("/api/v1/system/diagnostics", headers=auth_headers)
    assert paused.json()["controls"]["automation_paused"] is True
    assert any("paused" in item for item in paused.json()["warnings"])
