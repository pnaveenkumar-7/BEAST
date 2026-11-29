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


def new_conversation(client: TestClient, auth_headers: dict[str, str]) -> str:
    response = client.post(
        "/api/v1/conversations",
        headers=auth_headers,
        json={"title": "Automation chat"},
    )
    assert response.status_code == 201
    return response.json()["id"]


def send_message(
    client: TestClient,
    auth_headers: dict[str, str],
    conversation_id: str,
    content: str,
) -> dict[str, Any]:
    response = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=auth_headers,
        json={"content": content},
    )
    assert response.status_code == 200
    return response.json()


def create_device_and_root(
    client: TestClient,
    auth_headers: dict[str, str],
    root_path: Path,
    name: str = "Acer",
) -> tuple[str, str]:
    device = client.post(
        "/api/v1/devices",
        headers=auth_headers,
        json={"name": name, "os": "Windows"},
    )
    assert device.status_code == 201
    device_id = device.json()["id"]

    root = client.post(
        f"/api/v1/devices/{device_id}/roots",
        headers=auth_headers,
        json={"label": "Documents", "path": str(root_path)},
    )
    assert root.status_code == 201
    return device_id, root.json()["id"]


def test_unknown_request_returns_no_plan(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    create_device_and_root(client, auth_headers, root_path)

    conversation_id = new_conversation(client, auth_headers)
    response = send_message(client, auth_headers, conversation_id, "hello there")
    assert response["proposal"]["plan"] is None
    assert "I can plan" in response["assistant_message"]["content"]

    detail = client.get(f"/api/v1/conversations/{conversation_id}", headers=auth_headers)
    assert detail.status_code == 200
    assert [message["role"] for message in detail.json()["messages"]] == ["USER", "ASSISTANT"]


def test_read_only_search_plan_is_executable(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    create_device_and_root(client, auth_headers, root_path)

    conversation_id = new_conversation(client, auth_headers)
    response = send_message(client, auth_headers, conversation_id, "find notes .txt")
    proposal = response["proposal"]
    assert proposal["plan"]["risk"] == "READ_ONLY"
    assert proposal["plan"]["steps"][0]["tool"] == "files.search"
    assert proposal["plan"]["steps"][0]["arguments"]["query"] == "notes .txt"
    assert proposal["warnings"][0].startswith("Cloud AI is disabled")

    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={"plan": proposal["plan"]},
    )
    assert created.status_code == 201
    executed = client.post(
        f"/api/v1/tasks/{created.json()['id']}/execute",
        headers=auth_headers,
    )
    assert executed.status_code == 200
    assert executed.json()["status"] == "SUCCEEDED"


def test_change_plan_includes_preview_and_approval(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    (root_path / "archive").mkdir()
    create_device_and_root(client, auth_headers, root_path)

    conversation_id = new_conversation(client, auth_headers)
    response = send_message(
        client,
        auth_headers,
        conversation_id,
        "move notes.txt to archive/notes.txt",
    )
    proposal = response["proposal"]
    assert proposal["plan"]["risk"] == "SENSITIVE_CHANGE"
    assert proposal["plan"]["requires_approval"] is True
    assert [step["tool"] for step in proposal["plan"]["steps"]] == [
        "files.preview_changes",
        "files.move",
    ]
    operations = proposal["preview_operations"]
    assert operations == [
        {
            "action": "move",
            "source": "notes.txt",
            "destination": "archive/notes.txt",
        }
    ]

    preview = client.post(
        "/api/v1/tools/preview",
        headers=auth_headers,
        json={
            "device_id": proposal["plan"]["target_device_id"],
            "root_id": proposal["plan"]["steps"][0]["arguments"]["root_id"],
            "operations": operations,
        },
    )
    assert preview.status_code == 200
    assert preview.json()["safe"] is True

    created = client.post(
        "/api/v1/tasks",
        headers=auth_headers,
        json={"plan": proposal["plan"]},
    )
    assert created.status_code == 201
    task_id = created.json()["id"]
    approved = client.post(
        f"/api/v1/tasks/{task_id}/approve",
        headers=auth_headers,
        json={"decision": "APPROVED"},
    )
    assert approved.status_code == 200

    executed = client.post(f"/api/v1/tasks/{task_id}/execute", headers=auth_headers)
    assert executed.status_code == 200
    assert executed.json()["status"] == "SUCCEEDED"
    assert (root_path / "archive" / "notes.txt").read_text(encoding="utf-8") == "hello"


def test_device_tag_disambiguates_devices(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    first_root = tmp_path / "first"
    first_root.mkdir()
    second_root = tmp_path / "second"
    second_root.mkdir()
    first_id, _ = create_device_and_root(client, auth_headers, first_root, name="Acer")
    create_device_and_root(client, auth_headers, second_root, name="Lenovo")

    conversation_id = new_conversation(client, auth_headers)
    response = send_message(
        client,
        auth_headers,
        conversation_id,
        f"device:{first_id} list files",
    )
    assert response["proposal"]["plan"]["target_device_id"] == first_id
    assert response["proposal"]["plan"]["steps"][0]["tool"] == "files.list"


def test_path_escape_in_change_request_is_rejected(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
) -> None:
    root_path = tmp_path / "approved"
    root_path.mkdir()
    create_device_and_root(client, auth_headers, root_path)

    conversation_id = new_conversation(client, auth_headers)
    response = send_message(
        client,
        auth_headers,
        conversation_id,
        "move ../secret.txt to notes.txt",
    )
    assert response["proposal"]["plan"] is None
    assert "relative" in response["assistant_message"]["content"]


def test_ai_status_does_not_expose_key(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/ai/status", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "none"
    assert body["enabled"] is False
    assert "local_templates" in body["capabilities"]
    assert "api_key" not in body
