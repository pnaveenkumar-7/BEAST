from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.automation.path_policy import resolve_root
from app.tools.handlers import ToolExecutionContext, execute_tool


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def enrol_device(client: TestClient, code: str, name: str = "Acer Agent") -> dict[str, Any]:
    response = client.post(
        "/api/v1/agent/enrol",
        json={
            "code": code,
            "name": name,
            "os": "Windows",
            "agent_version": "0.1.0",
            "capabilities": ["files.read", "files.write", "system.read"],
        },
    )
    assert response.status_code == 201
    return response.json()


def agent_headers(credential: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {credential}"}


def create_enrolled_device(
    client: TestClient, auth_headers: dict[str, str], name: str = "Acer Agent"
) -> dict[str, Any]:
    code_response = client.post("/api/v1/devices/enrolment-codes", headers=auth_headers)
    assert code_response.status_code == 201
    return enrol_device(client, code_response.json()["code"], name=name)


def test_enrolment_code_is_single_use(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    code_response = client.post("/api/v1/devices/enrolment-codes", headers=auth_headers)
    assert code_response.status_code == 201
    code = code_response.json()["code"]

    enrolled = enrol_device(client, code)
    assert enrolled["device_id"]
    assert enrolled["credential"]

    reused = client.post(
        "/api/v1/agent/enrol",
        json={"code": code, "name": "Rogue Device"},
    )
    assert reused.status_code == 401

    devices = client.get("/api/v1/devices", headers=auth_headers)
    assert devices.status_code == 200
    assert len(devices.json()) == 1
    assert devices.json()[0]["status"] == "ONLINE"
    assert devices.json()[0]["agent_version"] == "0.1.0"


def test_owner_endpoints_require_authentication(client: TestClient) -> None:
    code_response = client.post("/api/v1/devices/enrolment-codes")
    assert code_response.status_code == 401


def test_heartbeat_updates_device(client: TestClient, auth_headers: dict[str, str]) -> None:
    enrolled = create_enrolled_device(client, auth_headers)
    headers = agent_headers(enrolled["credential"])

    invalid = client.post(
        "/api/v1/agent/heartbeat",
        headers=agent_headers("not-a-real-credential"),
        json={"agent_version": "0.1.0"},
    )
    assert invalid.status_code == 401

    response = client.post(
        "/api/v1/agent/heartbeat",
        headers=headers,
        json={"agent_version": "0.2.0", "capabilities": ["files.read"]},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["agent_version"] == "0.2.0"
    assert body["last_seen_at"] is not None

    devices = client.get("/api/v1/devices", headers=auth_headers)
    assert devices.json()[0]["agent_version"] == "0.2.0"


def test_agent_job_lifecycle_moves_file(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    (root_path / "archive").mkdir()

    enrolled = create_enrolled_device(client, auth_headers)
    device_id = enrolled["device_id"]

    root_response = client.post(
        f"/api/v1/devices/{device_id}/roots",
        headers=auth_headers,
        json={"label": "Test root", "path": str(root_path)},
    )
    assert root_response.status_code == 201
    root_id = root_response.json()["id"]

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

    approval = client.post(
        f"/api/v1/tasks/{task_id}/approve",
        headers=auth_headers,
        json={"decision": "APPROVED"},
    )
    assert approval.status_code == 200

    dispatch = client.post(f"/api/v1/tasks/{task_id}/dispatch", headers=auth_headers)
    assert dispatch.status_code == 200
    job_id = dispatch.json()["job_id"]

    local_execution = client.post(
        f"/api/v1/tasks/{task_id}/execute",
        headers=auth_headers,
    )
    assert local_execution.status_code == 409

    next_job = client.get("/api/v1/agent/jobs/next", headers=agent_headers(enrolled["credential"]))
    assert next_job.status_code == 200
    job = next_job.json()
    assert job["id"] == job_id
    assert job["payload_json"]["task_id"] == task_id
    assert job["payload_json"]["plan"]["steps"][0]["tool"] == "files.move"

    # Simulate the agent executing the approved plan against its approved root.
    context = ToolExecutionContext({root_id: resolve_root(root_path)})
    step_arguments = job["payload_json"]["plan"]["steps"][0]["arguments"]
    local_result = execute_tool("files.move", step_arguments, context)
    assert local_result["succeeded"] == 1

    acknowledged = client.post(
        f"/api/v1/agent/jobs/{job_id}/ack",
        headers=agent_headers(enrolled["credential"]),
    )
    assert acknowledged.status_code == 200
    assert acknowledged.json()["status"] == "RUNNING"

    result = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=agent_headers(enrolled["credential"]),
        json={
            "status": "SUCCEEDED",
            "result": {
                "steps": [
                    {
                        "step_no": 1,
                        "tool": "files.move",
                        "status": "SUCCEEDED",
                    }
                ]
            },
        },
    )
    assert result.status_code == 200
    assert result.json()["status"] == "SUCCEEDED"

    duplicate = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=agent_headers(enrolled["credential"]),
        json={"status": "SUCCEEDED"},
    )
    assert duplicate.status_code == 409

    detail = client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["status"] == "SUCCEEDED"
    assert (root_path / "archive" / "notes.txt").read_text(encoding="utf-8") == "hello"

    empty = client.get("/api/v1/agent/jobs/next", headers=agent_headers(enrolled["credential"]))
    assert empty.status_code == 200
    assert empty.json() is None


def test_agent_cannot_take_another_devices_job(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    first = create_enrolled_device(client, auth_headers, name="Acer")
    second = create_enrolled_device(client, auth_headers, name="Other device")

    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={
            "plan": {
                "target_device_id": first["device_id"],
                "steps": [{"tool": "system.metrics", "arguments": {}}],
                "risk": "READ_ONLY",
                "requires_approval": False,
            }
        },
    )
    assert created.status_code == 201
    dispatched = client.post(
        f"/api/v1/tasks/{created.json()['id']}/dispatch", headers=auth_headers
    )
    assert dispatched.status_code == 200
    job_id = dispatched.json()["job_id"]

    other_next = client.get(
        "/api/v1/agent/jobs/next", headers=agent_headers(second["credential"])
    )
    assert other_next.status_code == 200
    assert other_next.json() is None

    other_ack = client.post(
        f"/api/v1/agent/jobs/{job_id}/ack",
        headers=agent_headers(second["credential"]),
    )
    assert other_ack.status_code == 404
    other_result = client.post(
        f"/api/v1/agent/jobs/{job_id}/result",
        headers=agent_headers(second["credential"]),
        json={"status": "SUCCEEDED"},
    )
    assert other_result.status_code == 404

    rightful_next = client.get(
        "/api/v1/agent/jobs/next", headers=agent_headers(first["credential"])
    )
    assert rightful_next.json()["id"] == job_id


def test_paused_device_cannot_poll_jobs(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    enrolled = create_enrolled_device(client, auth_headers)
    paused = client.post(
        f"/api/v1/devices/{enrolled['device_id']}/pause",
        headers=auth_headers,
    )
    assert paused.status_code == 200
    assert paused.json()["status"] == "PAUSED"

    response = client.get(
        "/api/v1/agent/jobs/next",
        headers=agent_headers(enrolled["credential"]),
    )
    assert response.status_code == 403


def test_revoked_device_invalidates_credential(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    enrolled = create_enrolled_device(client, auth_headers)
    revoked = client.post(
        f"/api/v1/devices/{enrolled['device_id']}/revoke",
        headers=auth_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["status"] == "REVOKED"

    response = client.get(
        "/api/v1/agent/jobs/next",
        headers=agent_headers(enrolled["credential"]),
    )
    assert response.status_code == 401
