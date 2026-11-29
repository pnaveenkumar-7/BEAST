import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.core.config import Settings


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_security_headers_on_api_and_dashboard(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cross-Origin-Opener-Policy"] == "same-origin"
    assert "Content-Security-Policy" not in response.headers

    dashboard = client.get("/dashboard")
    assert dashboard.status_code == 200
    assert "default-src 'self'" in dashboard.headers["Content-Security-Policy"]
    assert "connect-src 'self'" in dashboard.headers["Content-Security-Policy"]


def test_correlation_id_header_is_sanitized(client: TestClient) -> None:
    accepted = client.get("/health", headers={"X-Correlation-ID": "ci-run.42"})
    assert accepted.headers["X-Correlation-ID"] == "ci-run.42"

    rejected = client.get("/health", headers={"X-Correlation-ID": "bad value;drop"})
    assert rejected.status_code == 200
    assert rejected.headers["X-Correlation-ID"] != "bad value;drop"
    assert len(rejected.headers["X-Correlation-ID"]) == 36


def test_enrolment_code_creation_is_rate_limited(
    client: TestClient,
    auth_headers: dict[str, str],
) -> None:
    responses = [
        client.post("/api/v1/devices/enrolment-codes", headers=auth_headers)
        for _ in range(6)
    ]
    assert [item.status_code for item in responses] == [201] * 5 + [429]
    assert responses[-1].json()["code"] == "RATE_LIMITED"


def test_agent_enrol_attempts_are_rate_limited(client: TestClient) -> None:
    responses = [
        client.post(
            "/api/v1/agent/enrol",
            json={"code": f"invalid-{index}", "name": "Acer"},
        )
        for index in range(11)
    ]
    assert [item.status_code for item in responses[:10]] == [401] * 10
    assert responses[-1].status_code == 429
    assert responses[-1].json()["code"] == "RATE_LIMITED"


def test_production_settings_reject_weak_secrets_and_plain_http_origins() -> None:
    with pytest.raises(ValidationError, match="at least 32 characters"):
        Settings(
            environment="production",
            secret_key="short",
            cors_origins=["https://beast.example"],
        )

    with pytest.raises(ValidationError, match="HTTPS URLs"):
        Settings(
            environment="production",
            secret_key="s" * 32,
            cors_origins=["http://beast.example"],
        )

    valid = Settings(
        environment="production",
        secret_key="s" * 32,
        cors_origins=["https://beast.example"],
    )
    assert valid.environment == "production"
