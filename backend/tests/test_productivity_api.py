from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def other_headers(
    client: TestClient,
    session_factory: sessionmaker[Session],
    username: str,
) -> dict[str, str]:
    with session_factory() as db:
        create_user(db, username, "another-strong-password")
    login = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": "another-strong-password"},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_notes_crud_and_owner_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    created = client.post(
        "/api/v1/notes",
        headers=auth_headers,
        json={"title": "Project notes", "content": "Review the backup plan"},
    )
    assert created.status_code == 201
    note_id = created.json()["id"]

    assert client.get("/api/v1/notes", headers=auth_headers).json()[0]["id"] == note_id
    assert client.get(f"/api/v1/notes/{note_id}", headers=auth_headers).status_code == 200

    updated = client.patch(
        f"/api/v1/notes/{note_id}",
        headers=auth_headers,
        json={"content": "Review the restore plan"},
    )
    assert updated.status_code == 200
    assert "restore" in updated.json()["content"]

    intruder = other_headers(client, session_factory, "note-intruder")
    assert client.get("/api/v1/notes", headers=intruder).json() == []
    assert client.get(f"/api/v1/notes/{note_id}", headers=intruder).status_code == 404
    assert (
        client.patch(
            f"/api/v1/notes/{note_id}",
            headers=intruder,
            json={"title": "Stolen"},
        ).status_code
        == 404
    )

    deleted = client.delete(f"/api/v1/notes/{note_id}", headers=auth_headers)
    assert deleted.status_code == 204
    assert client.get("/api/v1/notes", headers=auth_headers).json() == []


def test_reminders_lifecycle_and_owner_isolation(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    past = (datetime.now(UTC) - timedelta(minutes=5)).isoformat()
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()

    due = client.post(
        "/api/v1/reminders",
        headers=auth_headers,
        json={"title": "Restore backup", "due_at": past},
    )
    assert due.status_code == 201
    later = client.post(
        "/api/v1/reminders",
        headers=auth_headers,
        json={"title": "Weekly review", "due_at": future, "body": "Check audit log"},
    )
    assert later.status_code == 201

    due_only = client.get(
        "/api/v1/reminders", headers=auth_headers, params={"due_only": True}
    )
    assert [item["id"] for item in due_only.json()] == [due.json()["id"]]

    completed = client.post(
        f"/api/v1/reminders/{due.json()['id']}/complete", headers=auth_headers
    )
    assert completed.json()["status"] == "COMPLETED"
    assert completed.json()["completed_at"] is not None
    assert client.get(
        "/api/v1/reminders", headers=auth_headers, params={"due_only": True}
    ).json() == []

    cancelled = client.post(
        f"/api/v1/reminders/{later.json()['id']}/cancel", headers=auth_headers
    )
    assert cancelled.json()["status"] == "CANCELLED"

    intruder = other_headers(client, session_factory, "reminder-intruder")
    assert client.get("/api/v1/reminders", headers=intruder).json() == []
    assert (
        client.post(
            f"/api/v1/reminders/{due.json()['id']}/complete", headers=intruder
        ).status_code
        == 404
    )

    deleted = client.delete(
        f"/api/v1/reminders/{due.json()['id']}", headers=auth_headers
    )
    assert deleted.status_code == 204


def test_voice_status_reports_no_server_credentials(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/voice/status", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["stt_provider"] == "none"
    assert body["tts_provider"] == "none"
    assert body["server_side_processing"] is False
    assert "capabilities" in body


def _read_only_plan(client: TestClient, headers: dict[str, str], root_path: Path) -> dict[str, Any]:
    device = client.post(
        "/api/v1/devices", headers=headers, json={"name": "Acer", "os": "Windows"}
    )
    assert device.status_code == 201
    device_id = device.json()["id"]
    root = client.post(
        f"/api/v1/devices/{device_id}/roots",
        headers=headers,
        json={"label": "Documents", "path": str(root_path)},
    )
    assert root.status_code == 201
    return {
        "target_device_id": device_id,
        "steps": [
            {
                "tool": "files.list",
                "arguments": {"device_id": device_id, "root_id": root.json()["id"]},
            }
        ],
        "risk": "READ_ONLY",
        "requires_approval": False,
    }


def test_task_cancellation_before_agent_start(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    plan = _read_only_plan(client, auth_headers, root_path)
    created = client.post(
        "/api/v1/tasks", headers=auth_headers, json={"plan": plan}
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    cancelled = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "CANCELLED"

    repeated = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
    assert repeated.status_code == 409
    assert repeated.json()["code"] == "TASK_NOT_CANCELLABLE"


def test_completed_task_cannot_be_cancelled(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    plan = _read_only_plan(client, auth_headers, root_path)
    created = client.post(
        "/api/v1/tasks", headers=auth_headers, json={"plan": plan}
    )
    task_id = created.json()["id"]
    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.json()["status"] == "SUCCEEDED"

    cancelled = client.post(f"/api/v1/tasks/{task_id}/cancel", headers=auth_headers)
    assert cancelled.status_code == 409
