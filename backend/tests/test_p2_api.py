from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user
from app.core.clock import utcnow
from app.database.models import AgentJob, AuditEvent, Task
from app.workflows.service import run_due_workflows

PASSWORD = "correct-horse-battery-staple"


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    return login(client, "owner")


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_other_owner(
    client: TestClient, session_factory: sessionmaker[Session]
) -> dict[str, str]:
    with session_factory() as db:
        create_user(db, "other", PASSWORD)
    return login(client, "other")


def create_device_and_root(
    client: TestClient,
    auth_headers: dict[str, str],
    root_path: Path,
) -> tuple[str, str]:
    device = client.post(
        "/api/v1/devices",
        headers=auth_headers,
        json={"name": "P2 device", "os": "Windows"},
    )
    assert device.status_code == 201
    device_id = device.json()["id"]
    root = client.post(
        f"/api/v1/devices/{device_id}/roots",
        headers=auth_headers,
        json={"label": "P2 root", "path": str(root_path)},
    )
    assert root.status_code == 201
    return device_id, root.json()["id"]


def read_plan(device_id: str, root_id: str) -> dict[str, Any]:
    return {
        "target_device_id": device_id,
        "steps": [
            {
                "tool": "files.list",
                "arguments": {
                    "device_id": device_id,
                    "root_id": root_id,
                    "path": ".",
                },
            }
        ],
        "risk": "READ_ONLY",
        "requires_approval": False,
        "plan_version": 1,
    }


def create_task(
    client: TestClient, auth_headers: dict[str, str], plan: dict[str, Any]
) -> str:
    created = client.post(
        "/api/v1/tasks", headers=auth_headers, json={"plan": plan}
    )
    assert created.status_code == 201, created.text
    return str(created.json()["id"])


def rename_conversation(client: TestClient, headers: dict[str, str], title: str) -> str:
    created = client.post(
        "/api/v1/conversations", headers=headers, json={"title": title}
    )
    assert created.status_code == 201
    conversation_id = created.json()["id"]
    renamed = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        headers=headers,
        json={"title": f"{title} renamed"},
    )
    assert renamed.status_code == 200
    return conversation_id


def test_audit_viewer_is_owner_scoped_filtered_and_advertised(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    own_conversation = rename_conversation(client, auth_headers, "Owner history")
    other_headers = create_other_owner(client, session_factory)
    other_conversation = rename_conversation(client, other_headers, "Other history")

    response = client.get(
        "/api/v1/audit/events",
        headers=auth_headers,
        params={"event_type": "CONVERSATION_RENAMED"},
    )
    assert response.status_code == 200
    targets = {event["target"] for event in response.json()}
    assert own_conversation in targets
    assert other_conversation not in targets
    assert all(event["outcome"] == "SUCCESS" for event in response.json())

    filtered = client.get(
        "/api/v1/audit/events",
        headers=auth_headers,
        params={"target": own_conversation},
    )
    assert [event["target"] for event in filtered.json()] == [own_conversation]

    version = client.get("/api/v1/system/version", headers=auth_headers)
    capabilities = version.json()["capabilities"]
    for capability in (
        "audit.events.list",
        "files.delete",
        "files.restore",
        "tasks.reconcile",
        "tasks.result.download",
        "workflows.runs",
        "notifications.fcm.tokens",
    ):
        assert capability in capabilities


def test_workflow_runs_are_persisted_and_owner_scoped(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    device_id, root_id = create_device_and_root(client, auth_headers, tmp_path)
    start_at = (utcnow() - timedelta(minutes=1)).isoformat()
    created = client.post(
        "/api/v1/workflows",
        headers=auth_headers,
        json={
            "name": "Hourly listing",
            "plan": read_plan(device_id, root_id),
            "interval_seconds": 60,
            "max_runs": 2,
            "start_at": start_at,
        },
    )
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]

    with session_factory() as db:
        summary = run_due_workflows(db, now=utcnow() + timedelta(seconds=1))
    assert summary["created"] == 1

    runs = client.get(
        f"/api/v1/workflows/{workflow_id}/runs", headers=auth_headers
    )
    assert runs.status_code == 200
    assert len(runs.json()) == 1
    run = runs.json()[0]
    assert run["run_number"] == 1
    assert run["status"] == "VALIDATED"
    task_id = run["task_id"]

    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    settled = client.get(
        f"/api/v1/workflows/{workflow_id}/runs", headers=auth_headers
    ).json()
    assert settled[0]["status"] == "SUCCEEDED"
    assert settled[0]["completed_at"] is not None

    other_headers = create_other_owner(client, session_factory)
    assert (
        client.get(
            f"/api/v1/workflows/{workflow_id}/runs", headers=other_headers
        ).status_code
        == 404
    )


def test_delete_preview_approval_quarantine_and_result_download(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "victim.txt").write_text("delete me", encoding="utf-8")
    (root_path / "keep.txt").write_text("keep me", encoding="utf-8")
    device_id, root_id = create_device_and_root(client, auth_headers, root_path)

    preview = client.post(
        "/api/v1/tools/preview-delete",
        headers=auth_headers,
        json={
            "device_id": device_id,
            "root_id": root_id,
            "paths": ["victim.txt"],
        },
    )
    assert preview.status_code == 200
    assert preview.json()["count"] == 1
    assert preview.json()["total_bytes"] == len("delete me")

    bulk = client.post(
        "/api/v1/tools/preview-delete",
        headers=auth_headers,
        json={
            "device_id": device_id,
            "root_id": root_id,
            "paths": ["victim.txt", "keep.txt"],
        },
    )
    assert bulk.status_code == 422
    assert bulk.json()["code"] == "BULK_DELETE_CONFIRMATION_REQUIRED"

    expected = [
        {
            "path": item["source"],
            "checksum": item["checksum"],
            "size": item["size"],
        }
        for item in preview.json()["preview"]
    ]
    arguments = {
        "device_id": device_id,
        "root_id": root_id,
        "paths": ["victim.txt"],
        "expected": expected,
    }
    plan: dict[str, Any] = {
        "target_device_id": device_id,
        "steps": [{"tool": "files.delete", "arguments": arguments}],
        "risk": "DESTRUCTIVE_OR_EXTERNAL",
        "requires_approval": True,
        "plan_version": 1,
    }
    unapproved = dict(plan, requires_approval=False)
    denied = client.post(
        "/api/v1/tasks", headers=auth_headers, json={"plan": unapproved}
    )
    assert denied.status_code == 403
    assert denied.json()["code"] == "APPROVAL_FLAG_MISMATCH"

    task_id = create_task(client, auth_headers, plan)
    approved = client.post(
        f"/api/v1/tasks/{task_id}/approve",
        headers=auth_headers,
        json={"decision": "APPROVED", "expires_in_minutes": 5},
    )
    assert approved.status_code == 200
    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    body = executed.json()
    assert body["status"] == "SUCCEEDED"
    result = body["result_json"]["steps"][0]["result"]
    assert result["succeeded"] == 1
    assert result["failed"] == 0
    assert not (root_path / "victim.txt").exists()
    assert (root_path / result["results"][0]["quarantine_path"]).exists()
    assert (root_path / "keep.txt").exists()

    download = client.get(f"/api/v1/tasks/{task_id}/result", headers=auth_headers)
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("application/json")
    assert "attachment" in download.headers["content-disposition"]
    assert download.json()["status"] == "SUCCEEDED"

    other_headers = create_other_owner(client, session_factory)
    assert (
        client.get(
            f"/api/v1/tasks/{task_id}/result", headers=other_headers
        ).status_code
        == 404
    )

    with session_factory() as db:
        events = db.scalars(
            select(AuditEvent).where(
                AuditEvent.event_type.in_(
                    ["FILE_DELETE_QUARANTINED", "TASK_RESULT_DOWNLOADED"]
                )
            )
        ).all()
        assert {event.event_type for event in events} >= {
            "FILE_DELETE_QUARANTINED",
            "TASK_RESULT_DOWNLOADED",
        }


def test_delete_execution_refuses_file_changed_after_preview(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "victim.txt").write_text("original", encoding="utf-8")
    device_id, root_id = create_device_and_root(client, auth_headers, root_path)

    preview = client.post(
        "/api/v1/tools/preview-delete",
        headers=auth_headers,
        json={"device_id": device_id, "root_id": root_id, "paths": ["victim.txt"]},
    )
    assert preview.status_code == 200
    expected = [
        {
            "path": item["source"],
            "checksum": item["checksum"],
            "size": item["size"],
        }
        for item in preview.json()["preview"]
    ]
    plan: dict[str, Any] = {
        "target_device_id": device_id,
        "steps": [
            {
                "tool": "files.delete",
                "arguments": {
                    "device_id": device_id,
                    "root_id": root_id,
                    "paths": ["victim.txt"],
                    "expected": expected,
                },
            }
        ],
        "risk": "DESTRUCTIVE_OR_EXTERNAL",
        "requires_approval": True,
        "plan_version": 1,
    }
    task_id = create_task(client, auth_headers, plan)
    assert (
        client.post(
            f"/api/v1/tasks/{task_id}/approve",
            headers=auth_headers,
            json={"decision": "APPROVED", "expires_in_minutes": 5},
        ).status_code
        == 200
    )

    (root_path / "victim.txt").write_text("tampered", encoding="utf-8")
    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    body = executed.json()
    assert body["status"] == "FAILED"
    assert "changed since preview" in body["result_json"]["steps"][0]["error"]
    assert (root_path / "victim.txt").read_text(encoding="utf-8") == "tampered"
    assert not (root_path / ".beast-quarantine").exists()


def test_fcm_tokens_register_refresh_and_revoke_without_exposure(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    token = "fcm-" + "A" * 80
    registered = client.post(
        "/api/v1/notifications/fcm-tokens",
        headers=auth_headers,
        json={"token": token, "device_label": "Pixel"},
    )
    assert registered.status_code == 201
    assert token not in registered.text
    body = registered.json()
    assert body["device_label"] == "Pixel"
    assert body["enabled"] is True

    listed = client.get("/api/v1/notifications/fcm-tokens", headers=auth_headers)
    assert [item["id"] for item in listed.json()] == [body["id"]]
    assert token not in listed.text

    refreshed = client.post(
        "/api/v1/notifications/fcm-tokens",
        headers=auth_headers,
        json={"token": token, "device_label": "Pixel 2"},
    )
    assert refreshed.status_code == 201
    assert refreshed.json()["id"] == body["id"]
    assert refreshed.json()["device_label"] == "Pixel 2"

    other_headers = create_other_owner(client, session_factory)
    conflict = client.post(
        "/api/v1/notifications/fcm-tokens",
        headers=other_headers,
        json={"token": token, "device_label": "Stolen"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "FCM_TOKEN_CONFLICT"
    assert client.get(
        "/api/v1/notifications/fcm-tokens", headers=other_headers
    ).json() == []

    revoked = client.delete(
        f"/api/v1/notifications/fcm-tokens/{body['id']}", headers=auth_headers
    )
    assert revoked.status_code == 204
    assert (
        client.get("/api/v1/notifications/fcm-tokens", headers=auth_headers).json()
        == []
    )

    audit = client.get("/api/v1/audit/events", headers=auth_headers)
    assert token not in audit.text
    assert {"FCM_TOKEN_SAVED", "FCM_TOKEN_REVOKED"} <= {
        event["event_type"] for event in audit.json()
    }


def test_reconciliation_uses_job_evidence_and_never_assumes_success(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    tmp_path: Path,
) -> None:
    device_id, root_id = create_device_and_root(client, auth_headers, tmp_path)
    plan = read_plan(device_id, root_id)

    stale_task_id = create_task(client, auth_headers, plan)
    dispatched = client.post(
        f"/api/v1/tasks/{stale_task_id}/dispatch", headers=auth_headers
    )
    assert dispatched.status_code == 200
    with session_factory() as db:
        task = db.get(Task, stale_task_id)
        job = db.scalar(select(AgentJob).where(AgentJob.task_id == stale_task_id))
        assert task is not None and job is not None
        task.status = "RUNNING"
        task.updated_at = utcnow()
        job.status = "RUNNING"
        job.attempts = 1
        job.dispatched_at = utcnow() - timedelta(minutes=35)
        db.commit()

    stale = client.post(
        f"/api/v1/tasks/{stale_task_id}/reconcile", headers=auth_headers
    )
    assert stale.status_code == 200
    assert stale.json()["action"] == "INTERRUPTED_STALE_JOB"
    assert stale.json()["status"] == "INTERRUPTED"
    assert (
        client.get(
            f"/api/v1/tasks/{stale_task_id}", headers=auth_headers
        ).json()["status"]
        == "INTERRUPTED"
    )

    verified_task_id = create_task(client, auth_headers, plan)
    assert (
        client.post(
            f"/api/v1/tasks/{verified_task_id}/dispatch", headers=auth_headers
        ).status_code
        == 200
    )
    with session_factory() as db:
        task = db.get(Task, verified_task_id)
        job = db.scalar(select(AgentJob).where(AgentJob.task_id == verified_task_id))
        assert task is not None and job is not None
        task.status = "RUNNING"
        job.status = "SUCCEEDED"
        job.result_json = {"status": "SUCCEEDED", "steps": []}
        db.commit()

    verified = client.post(
        f"/api/v1/tasks/{verified_task_id}/reconcile", headers=auth_headers
    )
    assert verified.status_code == 200
    assert verified.json()["action"] == "VERIFIED_RESULT_APPLIED"
    assert verified.json()["status"] == "SUCCEEDED"
    detail = client.get(
        f"/api/v1/tasks/{verified_task_id}", headers=auth_headers
    ).json()
    assert detail["result_json"]["status"] == "SUCCEEDED"

    missing_task_id = create_task(client, auth_headers, plan)
    with session_factory() as db:
        task = db.get(Task, missing_task_id)
        assert task is not None
        task.status = "DISPATCHED"
        db.commit()
    missing = client.post(
        f"/api/v1/tasks/{missing_task_id}/reconcile", headers=auth_headers
    )
    assert missing.json()["action"] == "INTERRUPTED_NO_JOB"

    other_headers = create_other_owner(client, session_factory)
    assert (
        client.get(
            f"/api/v1/tasks/{stale_task_id}", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/tasks/{stale_task_id}/reconcile", headers=other_headers
        ).status_code
        == 404
    )

    audit = client.get(
        "/api/v1/audit/events",
        headers=auth_headers,
        params={"event_type": "TASK_RECONCILED"},
    )
    assert len(audit.json()) == 3
