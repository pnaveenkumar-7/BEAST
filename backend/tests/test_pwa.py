from fastapi.testclient import TestClient


def test_web_manifest_describes_installable_client(client: TestClient) -> None:
    response = client.get("/manifest.webmanifest")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/manifest+json")
    assert response.headers["cache-control"] == "no-cache"

    manifest = response.json()
    assert manifest["name"] == "BEAST Control"
    assert manifest["start_url"] == "/dashboard"
    assert manifest["display"] == "standalone"
    assert {icon["sizes"] for icon in manifest["icons"]} >= {"192x192", "512x512"}


def test_service_worker_caches_only_the_app_shell(client: TestClient) -> None:
    response = client.get("/sw.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-cache"

    source = response.text
    assert "beast-shell" in source
    assert 'cache.addAll(APP_SHELL)' in source
    assert 'url.pathname.startsWith("/api/")' in source
    assert 'caches.match("/dashboard")' in source
    assert "/api/v1" not in source
    assert 'self.addEventListener("push"' in source
    assert 'self.addEventListener("notificationclick"' in source
    assert "safeNotificationUrl" in source


def test_pwa_icons_are_served_as_png(client: TestClient) -> None:
    for size in (192, 512):
        response = client.get(f"/assets/icon-{size}.png")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/png"
        assert response.content.startswith(b"\x89PNG\r\n\x1a\n")


def test_dashboard_registers_manifest_and_service_worker(client: TestClient) -> None:
    dashboard = client.get("/")
    assert dashboard.status_code == 200
    assert 'rel="manifest"' in dashboard.text
    assert "/manifest.webmanifest" in dashboard.text
    assert 'id="notification-list"' in dashboard.text
    assert 'id="enable-notifications"' in dashboard.text
    assert 'id="diagnostics-status"' in dashboard.text
    assert 'id="toggle-automation"' in dashboard.text
    assert 'id="workflow-list"' in dashboard.text

    app_js = client.get("/assets/app.js")
    assert app_js.status_code == 200
    assert 'navigator.serviceWorker.register("/sw.js")' in app_js.text
    assert "Remote API base URLs must use HTTPS" in app_js.text
    assert "/notifications/subscriptions" in app_js.text
    assert "/system/diagnostics" in app_js.text
    assert "/system/controls" in app_js.text
    assert "/workflows" in app_js.text
    assert "sessionStorage" in app_js.text
