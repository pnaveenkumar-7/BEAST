from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user
from app.database.models import AuditEvent, Message

PASSWORD = "correct-horse-battery-staple"


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def login(client: TestClient, username: str) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def new_conversation(
    client: TestClient, headers: dict[str, str], title: str = "P1 conversation"
) -> str:
    response = client.post(
        "/api/v1/conversations",
        headers=headers,
        json={"title": title},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_conversation_rename_search_and_delete_are_owner_scoped(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    conversation_id = new_conversation(client, auth_headers, "Holiday planning")
    client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=auth_headers,
        json={"content": "remember the mountain cabin"},
    )

    with session_factory() as db:
        create_user(db, "other", PASSWORD)

    other_headers = login(client, "other")
    assert (
        client.get(
            f"/api/v1/conversations/{conversation_id}", headers=other_headers
        ).status_code
        == 404
    )
    assert (
        client.patch(
            f"/api/v1/conversations/{conversation_id}",
            headers=other_headers,
            json={"title": "Stolen"},
        ).status_code
        == 404
    )
    assert (
        client.delete(
            f"/api/v1/conversations/{conversation_id}", headers=other_headers
        ).status_code
        == 404
    )

    renamed = client.patch(
        f"/api/v1/conversations/{conversation_id}",
        headers=auth_headers,
        json={"title": "Mountain plans"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Mountain plans"

    by_title = client.get(
        "/api/v1/conversations/search",
        headers=auth_headers,
        params={"q": "Mountain"},
    )
    assert by_title.status_code == 200
    assert [item["id"] for item in by_title.json()] == [conversation_id]

    by_message = client.get(
        "/api/v1/conversations/search",
        headers=auth_headers,
        params={"q": "cabin"},
    )
    assert [item["id"] for item in by_message.json()] == [conversation_id]

    assert (
        client.get(
            "/api/v1/conversations/search",
            headers=other_headers,
            params={"q": "cabin"},
        ).json()
        == []
    )

    deleted = client.delete(
        f"/api/v1/conversations/{conversation_id}", headers=auth_headers
    )
    assert deleted.status_code == 204
    assert (
        client.get(
            f"/api/v1/conversations/{conversation_id}", headers=auth_headers
        ).status_code
        == 404
    )

    with session_factory() as db:
        events = db.scalars(
            select(AuditEvent).where(
                AuditEvent.event_type.in_(
                    ["CONVERSATION_RENAMED", "CONVERSATION_DELETED"]
                )
            )
        ).all()
        assert {event.event_type for event in events} == {
            "CONVERSATION_RENAMED",
            "CONVERSATION_DELETED",
        }


def test_chat_idempotency_prevents_duplicate_messages(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    conversation_id = new_conversation(client, auth_headers)
    headers = {**auth_headers, "Idempotency-Key": "chat-request-1"}
    payload = {"content": "hello there"}

    first = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json=payload,
    )
    assert first.status_code == 200
    second = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json=payload,
    )
    assert second.status_code == 200
    assert second.json() == first.json()

    with session_factory() as db:
        count = db.scalar(
            select(func.count()).select_from(Message).where(
                Message.conversation_id == conversation_id
            )
        )
        assert count == 2

    conflict = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "different request"},
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == "CHAT_IDEMPOTENCY_CONFLICT"


def test_streaming_chat_is_authenticated_replayable_and_token_free(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    conversation_id = new_conversation(client, auth_headers)
    headers = {
        **auth_headers,
        "Accept": "text/event-stream",
        "Idempotency-Key": "stream-1",
    }
    streamed = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers=headers,
        json={"content": "status please"},
    )
    assert streamed.status_code == 200
    assert streamed.headers["content-type"].startswith("text/event-stream")
    assert "access_token" not in str(streamed.url)
    assert "event: status" in streamed.text
    assert "event: delta" in streamed.text
    assert "event: complete" in streamed.text
    assert "id: stream-1" in streamed.text

    replay = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**auth_headers, "Accept": "text/event-stream", "Last-Event-ID": "stream-1"},
        json={"content": "status please"},
    )
    assert replay.status_code == 200
    assert replay.text == streamed.text

    missing_key = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={**auth_headers, "Accept": "text/event-stream"},
        json={"content": "status please"},
    )
    assert missing_key.status_code == 422
    assert missing_key.json()["code"] == "IDEMPOTENCY_KEY_REQUIRED"

    unauthenticated = client.post(
        f"/api/v1/conversations/{conversation_id}/messages",
        headers={"Accept": "text/event-stream", "Idempotency-Key": "stream-2"},
        json={"content": "status please"},
    )
    assert unauthenticated.status_code == 401


def test_sessions_can_be_listed_and_revoked(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    other_headers = login(client, "owner")
    sessions = client.get("/api/v1/auth/sessions", headers=auth_headers)
    assert sessions.status_code == 200
    assert len(sessions.json()) == 2
    assert sum(1 for item in sessions.json() if item["current"]) == 1

    target = next(item for item in sessions.json() if not item["current"])
    revoked = client.delete(
        f"/api/v1/auth/sessions/{target['id']}", headers=auth_headers
    )
    assert revoked.status_code == 204
    assert (
        client.get("/api/v1/auth/me", headers=other_headers).status_code == 401
    )
    assert client.get("/api/v1/auth/me", headers=auth_headers).status_code == 200
    assert (
        client.delete(
            "/api/v1/auth/sessions/does-not-exist", headers=auth_headers
        ).status_code
        == 404
    )


def test_version_contract_reports_capabilities_and_client_headers(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.get(
        "/api/v1/system/version",
        headers={
            **auth_headers,
            "X-BEAST-Client-Name": "beast-android",
            "X-BEAST-Client-Version": "1.0.0",
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["server_version"] == "1.0.0"
    assert body["api_version"] == "1"
    assert "conversations.messages.sse" in body["capabilities"]
    assert "tasks.approvals.history" in body["capabilities"]
    assert body["client_name"] == "beast-android"
    assert body["client_version"] == "1.0.0"

    unsafe = client.get(
        "/api/v1/system/version",
        headers={**auth_headers, "X-BEAST-Client-Version": "bad\nvalue"},
    )
    assert unsafe.json()["client_version"] is None


def test_task_detail_includes_approval_history(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    device = client.post(
        "/api/v1/devices",
        headers=auth_headers,
        json={"name": "Acer", "os": "Windows"},
    )
    assert device.status_code == 201
    device_id = device.json()["id"]

    plan: dict[str, Any] = {
        "target_device_id": device_id,
        "steps": [
            {
                "tool": "files.move",
                "arguments": {"source": "a.txt", "destination": "b.txt"},
            }
        ],
        "risk": "SENSITIVE_CHANGE",
        "requires_approval": True,
        "plan_version": 1,
    }
    created = client.post(
        "/api/v1/tasks", headers=auth_headers, json={"plan": plan}
    )
    assert created.status_code == 201
    task_id = created.json()["id"]

    approved = client.post(
        f"/api/v1/tasks/{task_id}/approve",
        headers=auth_headers,
        json={"decision": "APPROVED", "expires_in_minutes": 5},
    )
    assert approved.status_code == 200

    detail = client.get(f"/api/v1/tasks/{task_id}", headers=auth_headers)
    assert detail.status_code == 200
    approvals = detail.json()["approvals"]
    assert len(approvals) == 1
    assert approvals[0]["decision"] == "APPROVED"
    assert approvals[0]["plan_hash"] == detail.json()["plan_hash"]
