from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError
from pywebpush import WebPushException
from sqlalchemy.orm import Session, sessionmaker

from app.core.clock import utcnow
from app.core.config import Settings
from app.core.ids import new_id
from app.database.models import AgentJob, Notification, PushSubscription, Task, User
from app.jobs.service import complete_job
from app.notifications.service import dispatch_due_reminders, dispatch_pending_notifications

VALID_ENDPOINT = "https://fcm.googleapis.com/fcm/send/beast-test-token"
VALID_KEYS = {"p256dh": "A" * 87, "auth": "B" * 22}


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def owner_id(session_factory: sessionmaker[Session]) -> str:
    with session_factory() as db:
        return str(db.query(User).filter(User.username == "owner").one().id)


def configure_vapid(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = Settings(
        vapid_public_key="C" * 87,
        vapid_private_key=SecretStr("local-private-key"),
        vapid_subject="mailto:owner@example.com",
    )
    monkeypatch.setattr("app.notifications.service.get_settings", lambda: settings)


def create_due_reminder(client: TestClient, headers: dict[str, str], title: str) -> None:
    due_at = (utcnow() - timedelta(minutes=1)).isoformat()
    response = client.post(
        "/api/v1/reminders",
        headers=headers,
        json={"title": title, "due_at": due_at},
    )
    assert response.status_code == 201


def subscribe(client: TestClient, headers: dict[str, str], endpoint: str = VALID_ENDPOINT) -> str:
    response = client.post(
        "/api/v1/notifications/subscriptions",
        headers=headers,
        json={"endpoint": endpoint, "keys": VALID_KEYS},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def test_notification_config_reports_web_push_disabled(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    response = client.get("/api/v1/notifications/config", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["web_push_enabled"] is False
    assert body["vapid_public_key"] is None
    assert body["status"] == "not_configured"
    assert [item["name"] for item in body["providers"]] == [
        "web_push",
        "fcm",
        "native",
    ]
    assert all(item["enabled"] is False for item in body["providers"][:2])
    assert body["providers"][2]["enabled"] is True


def test_subscription_is_owner_scoped_and_does_not_expose_endpoint(
    client: TestClient, auth_headers: dict[str, str]
) -> None:
    subscription_id = subscribe(client, auth_headers)

    listed = client.get("/api/v1/notifications/subscriptions", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json() == [
        {"id": subscription_id, "created_at": listed.json()[0]["created_at"], "enabled": True}
    ]
    assert VALID_ENDPOINT not in listed.text

    invalid = client.post(
        "/api/v1/notifications/subscriptions",
        headers=auth_headers,
        json={
            "endpoint": "https://push.attacker.test/subscribe",
            "keys": VALID_KEYS,
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["code"] == "PUSH_ENDPOINT_NOT_ALLOWED"

    deleted = client.delete(
        f"/api/v1/notifications/subscriptions/{subscription_id}", headers=auth_headers
    )
    assert deleted.status_code == 204
    assert client.get(
        "/api/v1/notifications/subscriptions", headers=auth_headers
    ).json() == []


def test_due_reminder_creates_one_in_app_notification(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    create_due_reminder(client, auth_headers, "Stand up")

    with session_factory() as db:
        assert dispatch_due_reminders(db) == 1
        assert dispatch_due_reminders(db) == 0

    notifications = client.get("/api/v1/notifications", headers=auth_headers)
    assert notifications.status_code == 200
    due = [item for item in notifications.json() if item["type"] == "REMINDER_DUE"]
    assert len(due) == 1
    assert due[0]["payload"]["title"] == "Stand up"
    assert client.get(
        "/api/v1/notifications/unread-count", headers=auth_headers
    ).json() == {"count": 1}


def test_notifications_can_be_read_and_dismissed(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    create_due_reminder(client, auth_headers, "Review tasks")
    with session_factory() as db:
        dispatch_due_reminders(db)

    notification_id = client.get("/api/v1/notifications", headers=auth_headers).json()[0]["id"]
    assert client.post(
        f"/api/v1/notifications/{notification_id}/read", headers=auth_headers
    ).status_code == 204
    assert client.get(
        "/api/v1/notifications/unread-count", headers=auth_headers
    ).json() == {"count": 0}

    assert client.delete(
        f"/api/v1/notifications/{notification_id}", headers=auth_headers
    ).status_code == 204
    assert client.get("/api/v1/notifications", headers=auth_headers).json() == []


def test_push_dispatch_sends_only_title_body_and_dashboard_url(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subscribe(client, auth_headers)
    configure_vapid(monkeypatch)
    captured: dict[str, object] = {}

    def fake_webpush(**kwargs: object) -> str:
        captured.update(kwargs)
        return "sent"

    monkeypatch.setattr("app.notifications.service.webpush", fake_webpush)
    create_due_reminder(client, auth_headers, "Check backups")

    with session_factory() as db:
        dispatch_due_reminders(db)
        result = dispatch_pending_notifications(db)

    assert result == {"attempted": 1, "delivered": 1, "failed": 0}
    assert captured["vapid_private_key"] == "local-private-key"
    assert captured["vapid_claims"] == {"sub": "mailto:owner@example.com"}
    data = str(captured["data"])
    assert "Check backups" in data
    assert '"/dashboard"' in data
    assert "local-private-key" not in data
    assert VALID_ENDPOINT in str(captured["subscription_info"])

    with session_factory() as db:
        stored = db.query(Notification).one()
        assert stored.push_status == "DELIVERED"
        assert stored.delivered_at is not None
        subscription = db.query(PushSubscription).one()
        assert subscription.enabled is True
        assert subscription.last_used_at is not None


def test_permanent_push_failure_disables_subscription(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    subscribe(client, auth_headers)
    configure_vapid(monkeypatch)

    def gone(**_: object) -> None:
        error = WebPushException("gone")
        error.response = SimpleNamespace(status_code=410)  # type: ignore[attr-defined]
        raise error

    monkeypatch.setattr("app.notifications.service.webpush", gone)
    create_due_reminder(client, auth_headers, "Replace filter")

    with session_factory() as db:
        dispatch_due_reminders(db)
        assert dispatch_pending_notifications(db) == {
            "attempted": 1,
            "delivered": 0,
            "failed": 1,
        }

    with session_factory() as db:
        assert db.query(Notification).one().delivery_error == "WEBPUSH_HTTP_410"
        assert db.query(PushSubscription).one().enabled is False


def test_agent_result_creates_owner_notification(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
) -> None:
    device = client.post(
        "/api/v1/devices",
        headers=auth_headers,
        json={"name": "Acer", "os": "Windows"},
    )
    assert device.status_code == 201
    device_id = device.json()["id"]

    task_owner_id = owner_id(session_factory)
    with session_factory() as db:
        task = Task(
            id=new_id(),
            owner_id=task_owner_id,
            target_device_id=device_id,
            status="RUNNING",
            risk="READ_ONLY",
            plan_json={},
            correlation_id=new_id(),
        )
        job = AgentJob(
            id=new_id(),
            task_id=task.id,
            device_id=device_id,
            status="RUNNING",
            attempts=1,
            payload_json={},
        )
        db.add(task)
        db.flush()
        db.add(job)
        db.commit()
        complete_job(db, device_id, job.id, result={"status": "SUCCEEDED"})

    notifications = client.get("/api/v1/notifications", headers=auth_headers).json()
    assert any(item["type"] == "TASK_SUCCEEDED" for item in notifications)


def test_vapid_settings_require_all_values() -> None:
    with pytest.raises(ValidationError):
        Settings(vapid_public_key="C" * 87)
    with pytest.raises(ValidationError):
        Settings(
            vapid_public_key="short",
            vapid_private_key=SecretStr("private"),
            vapid_subject="mailto:owner@example.com",
        )
