import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.ai.provider import (
    CloudSuggestion,
    DisabledPlanner,
    OpenAICompatiblePlanner,
    PlanContext,
    get_planner,
)
from app.core.config import Settings


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def setup_device(
    client: TestClient,
    headers: dict[str, str],
    root_path: Path,
) -> tuple[str, str]:
    root_path.mkdir(parents=True, exist_ok=True)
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
    return device_id, root.json()["id"]


def chat_proposal(
    client: TestClient,
    headers: dict[str, str],
    content: str,
) -> dict[str, Any]:
    conversation = client.post(
        "/api/v1/conversations", headers=headers, json={"title": "Planning"}
    )
    assert conversation.status_code == 201
    response = client.post(
        f"/api/v1/conversations/{conversation.json()['id']}/messages",
        headers=headers,
        json={"content": content},
    )
    assert response.status_code == 200
    return response.json()["proposal"]


def test_valid_cloud_suggestion_is_accepted_after_local_revalidation(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device_id, root_id = setup_device(client, auth_headers, tmp_path / "approved")

    class FakePlanner:
        def propose(self, context: PlanContext) -> CloudSuggestion:
            assert context.target_device_id == device_id
            assert context.roots[0]["id"] == root_id
            assert all("path" not in root for root in context.roots)
            return CloudSuggestion(
                message="Cloud proposed a read-only listing.",
                plan={
                    "target_device_id": device_id,
                    "steps": [
                        {
                            "tool": "files.list",
                            "arguments": {
                                "device_id": device_id,
                                "root_id": root_id,
                            },
                        }
                    ],
                    "risk": "READ_ONLY",
                    "requires_approval": False,
                },
            )

    monkeypatch.setattr("app.planner.local.get_planner", lambda: FakePlanner())
    proposal = chat_proposal(client, auth_headers, "check files")
    assert proposal["plan"]["steps"][0]["tool"] == "files.list"
    assert any("revalidated" in item for item in proposal["warnings"])


def test_invalid_cloud_suggestion_falls_back_to_local_template(
    client: TestClient,
    auth_headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device_id, _ = setup_device(client, auth_headers, tmp_path / "approved")

    class FakePlanner:
        def propose(self, context: PlanContext) -> CloudSuggestion:
            return CloudSuggestion(
                message="Unsafe suggestion",
                plan={
                    "target_device_id": device_id,
                    "steps": [
                        {
                            "tool": "files.move",
                            "arguments": {
                                "device_id": device_id,
                                "source": "../../outside.txt",
                                "destination": "inside.txt",
                            },
                        }
                    ],
                    "risk": "SENSITIVE_CHANGE",
                    "requires_approval": True,
                },
            )

    monkeypatch.setattr("app.planner.local.get_planner", lambda: FakePlanner())
    proposal = chat_proposal(client, auth_headers, "system status")
    assert proposal["plan"]["steps"][0]["tool"] == "system.metrics"
    assert proposal["plan"]["risk"] == "READ_ONLY"


def test_factory_requires_key_model_and_secure_endpoint() -> None:
    without_key = Settings(
        ai_provider="openai-compatible",
        ai_model="test-model",
        ai_base_url="https://api.example.test/v1",
        ai_api_key=None,
    )
    assert isinstance(get_planner(without_key), DisabledPlanner)

    remote_http = Settings(
        ai_provider="openai-compatible",
        ai_model="test-model",
        ai_base_url="http://api.example.test/v1",
        ai_api_key=SecretStr("test-key"),
    )
    assert isinstance(get_planner(remote_http), DisabledPlanner)

    configured = Settings(
        ai_provider="openai-compatible",
        ai_model="test-model",
        ai_base_url="https://api.example.test/v1",
        ai_api_key=SecretStr("test-key"),
    )
    assert isinstance(get_planner(configured), OpenAICompatiblePlanner)


def test_adapter_sends_no_key_in_prompt_and_parses_structured_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    captured: dict[str, Any] = {}

    class FakeResponse:
        def raise_for_status(self) -> None:
            return None

        def json(self) -> dict[str, Any]:
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "message": "Read-only plan",
                                    "plan": {
                                        "target_device_id": "device-1",
                                        "steps": [],
                                        "risk": "READ_ONLY",
                                        "requires_approval": False,
                                    },
                                }
                            )
                        }
                    }
                ]
            }

    class FakeClient:
        def __init__(self, timeout: float) -> None:
            captured["timeout"] = timeout

        def __enter__(self) -> "FakeClient":
            return self

        def __exit__(self, *args: object) -> None:
            return None

        def post(self, url: str, *, headers: dict[str, str], json: dict[str, Any]) -> FakeResponse:
            captured["url"] = url
            captured["headers"] = headers
            captured["body"] = json
            return FakeResponse()

    monkeypatch.setattr("app.ai.provider.httpx.Client", FakeClient)
    planner = OpenAICompatiblePlanner(
        base_url="https://api.example.test/v1",
        model="test-model",
        api_key=SecretStr("test-key"),
    )
    suggestion = planner.propose(
        PlanContext(
            request="check files",
            target_device_id="device-1",
            devices=[{"id": "device-1", "name": "Acer", "os": "Windows"}],
            roots=[{"id": "root-1", "label": "Documents"}],
            allowed_tools=[{"name": "files.list", "arguments": ["device_id", "root_id"]}],
        )
    )

    assert suggestion is not None
    assert suggestion.message == "Read-only plan"
    assert captured["url"] == "https://api.example.test/v1/chat/completions"
    assert captured["headers"]["Authorization"] == "Bearer test-key"
    body_text = json.dumps(captured["body"])
    assert "test-key" not in body_text
    assert "check files" in body_text
