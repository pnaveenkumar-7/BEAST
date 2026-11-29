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


def preview(
    client: TestClient,
    headers: dict[str, str],
    provider: str,
    action: str,
    payload: dict[str, Any] | None = None,
) -> Any:
    return client.post(
        f"/api/v1/integrations/{provider}/preview",
        headers=headers,
        json={"action": action, "payload": payload or {}},
    )


def test_integration_catalogue_is_declarative(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = client.get("/api/v1/integrations", headers=auth_headers)
    assert response.status_code == 200
    providers = {item["id"]: item for item in response.json()}
    assert set(providers) == {"gmail", "google_calendar", "browser"}
    assert all(item["execution_enabled"] is False for item in providers.values())
    assert "gmail.send" in providers["gmail"]["required_scopes"]


def test_gmail_preview_has_no_side_effects(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    response = preview(
        client,
        auth_headers,
        "gmail",
        "send_message",
        {"to": "owner@example.com", "subject": "Test"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["execution_enabled"] is False
    assert body["required_scope"] == "gmail.send"
    assert body["requires_approval"] is True
    assert body["payload"]["to"] == "owner@example.com"
    assert any("No external call" in item for item in body["warnings"])


def test_unknown_provider_and_action_are_rejected(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    assert preview(client, auth_headers, "unknown", "navigate").status_code == 404
    assert preview(client, auth_headers, "gmail", "delete_all").status_code == 404


def test_browser_preview_enforces_https_and_domain_allowlist(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeSettings:
        browser_allowed_domains = ["example.com"]

    monkeypatch.setattr("app.integrations.router.get_settings", lambda: FakeSettings())

    insecure = preview(
        client,
        auth_headers,
        "browser",
        "navigate",
        {"url": "http://example.com"},
    )
    assert insecure.status_code == 403
    assert insecure.json()["code"] == "BROWSER_URL_DENIED"

    unknown = preview(
        client,
        auth_headers,
        "browser",
        "navigate",
        {"url": "https://evil.example"},
    )
    assert unknown.status_code == 403
    assert unknown.json()["code"] == "BROWSER_DOMAIN_DENIED"

    allowed = preview(
        client,
        auth_headers,
        "browser",
        "navigate",
        {"url": "https://docs.example.com/guide"},
    )
    assert allowed.status_code == 200
    assert allowed.json()["execution_enabled"] is False
    policy = allowed.json()["payload"]["browser_policy"]
    assert policy["isolated_context"] is True
    assert policy["host"] == "docs.example.com"
    assert policy["url"] == "https://docs.example.com/guide"
    assert "no_downloads" in policy["permissions"]


def test_browser_preview_enforces_strict_action_and_url_rules(
    client: TestClient,
    auth_headers: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class FakeSettings:
        browser_allowed_domains = ["example.com"]

    monkeypatch.setattr("app.integrations.router.get_settings", lambda: FakeSettings())

    cases = [
        ("navigate", {"url": "https://user:pass@example.com"}, "BROWSER_URL_DENIED"),
        ("navigate", {"url": "https://example.com/page#section"}, "BROWSER_URL_DENIED"),
        ("navigate", {"url": "https://example.com:8443/"}, "BROWSER_URL_DENIED"),
        ("navigate", {"url": "https://127.0.0.1/"}, "BROWSER_DOMAIN_DENIED"),
        ("navigate", {"url": "https://example.com/a/../b"}, "BROWSER_URL_DENIED"),
        ("navigate", {"url": "https://example.com/?token=secret"}, "BROWSER_QUERY_DENIED"),
    ]
    for action, payload, code in cases:
        response = preview(client, auth_headers, "browser", action, payload)
        assert response.status_code == 403, payload
        assert response.json()["code"] == code, payload

    mutation = preview(client, auth_headers, "browser", "submit_form", {"url": "https://example.com"})
    assert mutation.status_code == 404
