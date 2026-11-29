from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker


def test_liveness(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "app": "BEAST"}


def test_system_health_requires_owner_session(client: TestClient) -> None:
    response = client.get("/api/v1/system/health")
    assert response.status_code == 401
    assert response.json()["code"] == "UNAUTHORIZED"


def test_owner_login_me_and_logout(
    client: TestClient, owner: None, session_factory: sessionmaker
) -> None:
    login = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert login.status_code == 200
    body = login.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]

    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["username"] == "owner"

    health = client.get("/api/v1/system/health", headers=headers)
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert "X-Correlation-ID" in health.headers

    logout = client.post("/api/v1/auth/logout", headers=headers)
    assert logout.status_code == 204

    after_logout = client.get("/api/v1/auth/me", headers=headers)
    assert after_logout.status_code == 401


def test_bad_password_is_rejected(client: TestClient, owner: None) -> None:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "wrong-password"},
    )
    assert response.status_code == 401
