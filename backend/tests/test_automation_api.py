from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_device_and_root(
    client: TestClient,
    auth_headers: dict[str, str],
    root_path: Path,
) -> tuple[str, str]:
    device = client.post(
        "/api/v1/devices",
        headers=auth_headers,
        json={"name": "Acer Test", "os": "Windows"},
    )
    assert device.status_code == 201
    device_id = device.json()["id"]

    root = client.post(
        f"/api/v1/devices/{device_id}/roots",
        headers=auth_headers,
        json={"label": "Test root", "path": str(root_path)},
    )
    assert root.status_code == 201
    return device_id, root.json()["id"]


def test_read_only_task_searches_approved_root(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    device_id, root_id = create_device_and_root(client, auth_headers, root_path)

    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "request_text": "Find text files",
            "plan": {
                "target_device_id": device_id,
                "steps": [
                    {
                        "tool": "files.search",
                        "arguments": {
                            "device_id": device_id,
                            "root_id": root_id,
                            "extensions": [".txt"],
                        },
                    }
                ],
                "risk": "READ_ONLY",
                "requires_approval": False,
                "plan_version": 1,
            },
        },
    )
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["status"] == "VALIDATED"

    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    body = executed.json()
    assert body["status"] == "SUCCEEDED"
    assert body["steps"][0]["result_json"]["matches"][0]["name"] == "notes.txt"


def test_sensitive_task_requires_approval(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    (root_path / "archive").mkdir()
    device_id, root_id = create_device_and_root(client, auth_headers, root_path)

    plan: dict[str, Any] = {
        "target_device_id": device_id,
        "steps": [
            {
                "tool": "files.move",
                "arguments": {
                    "device_id": device_id,
                    "root_id": root_id,
                    "operations": [
                        {
                            "action": "move",
                            "source": "notes.txt",
                            "destination": "archive/notes.txt",
                        }
                    ],
                },
            }
        ],
        "risk": "SENSITIVE_CHANGE",
        "requires_approval": True,
        "plan_version": 1,
    }
    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={"plan": plan},
    )
    assert created.status_code == 201
    task_id = created.json()["id"]
    assert created.json()["status"] == "AWAITING_APPROVAL"

    premature = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert premature.status_code == 403
    assert not (root_path / "archive" / "notes.txt").exists()

    approved = client.post(
        f"/api/v1/tasks/{task_id}/approve",
        headers=auth_headers,
        json={"decision": "APPROVED"},
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "QUEUED"

    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    assert executed.json()["status"] == "SUCCEEDED"
    assert (root_path / "archive" / "notes.txt").read_text(encoding="utf-8") == "hello"


def test_path_escape_fails_task_safely(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    device_id, root_id = create_device_and_root(client, auth_headers, root_path)

    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "plan": {
                "target_device_id": device_id,
                "steps": [
                    {
                        "tool": "files.search",
                        "arguments": {
                            "device_id": device_id,
                            "root_id": root_id,
                            "path": "../",
                        },
                    }
                ],
                "risk": "READ_ONLY",
                "plan_version": 1,
            }
        },
    )
    assert created.status_code == 201
    executed = client.post(
        f"/api/v1/tasks/{created.json()['id']}/execute",
        headers=auth_headers,
    )
    assert executed.status_code == 200
    assert executed.json()["status"] == "FAILED"
    assert "escape" in executed.json()["steps"][0]["result_json"]["error"].lower()


def test_tools_endpoint_hides_prohibited_tools(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/tools", headers=auth_headers)
    assert response.status_code == 200
    names = {tool["name"] for tool in response.json()}
    assert "files.search" in names
    assert not any("shell" in name for name in names)
