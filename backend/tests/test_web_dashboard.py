from fastapi.testclient import TestClient


def test_dashboard_index_is_served(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "BEAST Control" in response.text
    assert "/assets/app.js" in response.text


def test_dashboard_alias_is_served(client: TestClient) -> None:
    response = client.get("/dashboard")
    assert response.status_code == 200
    assert "BEAST Control" in response.text


def test_dashboard_assets_are_served(client: TestClient) -> None:
    for path, expected in (
        ("/assets/app.js", "async function api("),
        ("/assets/styles.css", "--accent:"),
    ):
        response = client.get(path)
        assert response.status_code == 200
        assert expected in response.text
