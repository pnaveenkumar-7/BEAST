#!/usr/bin/env python3
"""Real-API R1 flow check for the Android client.

This exercises the same owner API calls the Android app makes against a local
development backend. It never logs credentials, tokens or FCM token values.
"""

from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from uuid import uuid4

BASE_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = BASE_DIR / "backend"


class ApiFailure(AssertionError):
    pass


class Client:
    def __init__(self, base_url: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.token: str | None = None

    def call(
        self,
        method: str,
        path: str,
        *,
        body: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        expected: int = 200,
    ) -> tuple[int, dict[str, str], Any]:
        url = self.base_url + path
        request_headers = {"Accept": "application/json", "X-Correlation-ID": f"p6-{uuid4().hex[:16]}"}
        if self.token:
            request_headers["Authorization"] = f"Bearer {self.token}"
        if headers:
            request_headers.update(headers)
        data = None
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            request_headers["Content-Type"] = "application/json"
        request = urllib.request.Request(url, data=data, headers=request_headers, method=method)
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                status = response.status
                raw = response.read().decode("utf-8")
                response_headers = {key.lower(): value for key, value in response.headers.items()}
        except urllib.error.HTTPError as error:
            status = error.code
            raw = error.read().decode("utf-8")
            response_headers = {key.lower(): value for key, value in error.headers.items()}
        if status != expected:
            snippet = ""
            if raw:
                try:
                    payload = json.loads(raw)
                    snippet = f" code={payload.get('code')} message={payload.get('message')}"
                except json.JSONDecodeError:
                    snippet = " non-json-body"
            raise ApiFailure(f"{method} {path}: expected {expected}, got {status}.{snippet}")
        parsed: Any = None
        if raw:
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError:
                parsed = raw
        return status, response_headers, parsed

    def sse_chat(
        self,
        conversation_id: str,
        content: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        url = f"{self.base_url}/api/v1/conversations/{conversation_id}/messages"
        request = urllib.request.Request(
            url,
            data=json.dumps({"content": content}).encode("utf-8"),
            headers={
                "Accept": "text/event-stream",
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.token}",
                "Idempotency-Key": idempotency_key,
            },
            method="POST",
        )
        events: list[tuple[str, dict[str, Any]]] = []
        with urllib.request.urlopen(request, timeout=30) as response:
            if response.status != 200:
                raise ApiFailure(f"SSE chat status {response.status}")
            event_name = ""
            data_lines: list[str] = []
            for raw_line in response:
                line = raw_line.decode("utf-8").rstrip("\r\n")
                if line == "":
                    completed = event_name == "complete"
                    if event_name and data_lines:
                        events.append((event_name, json.loads("".join(data_lines))))
                    event_name = ""
                    data_lines = []
                    if completed:
                        break
                    continue
                if line.startswith("event:"):
                    event_name = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].strip())
        complete = [payload for name, payload in events if name == "complete"]
        if not complete or "response" not in complete[-1]:
            raise ApiFailure("SSE stream did not complete with a ChatResponse")
        return complete[-1]["response"]


def check(label: str, condition: bool) -> None:
    if not condition:
        raise ApiFailure(label)
    print(f"PASS {label}")


def bootstrap_owner(username: str, password: str, database_url: str | None) -> None:
    if database_url:
        os.environ["BEAST_DATABASE_URL"] = database_url
    os.environ.setdefault("BEAST_ENVIRONMENT", "development")
    sys.path.insert(0, str(BACKEND_DIR))
    from app.auth.service import create_user, get_user_by_username
    from app.database.session import SessionLocal, init_db

    init_db()
    db = SessionLocal()
    try:
        if get_user_by_username(db, username) is None:
            create_user(db, username, password)
    finally:
        db.close()


def read_correlation(headers: dict[str, str]) -> str:
    return headers.get("x-correlation-id", "")


def run(base_url: str, username: str, password: str) -> None:
    client = Client(base_url)
    _, _, login = client.call(
        "POST",
        "/api/v1/auth/login",
        body={"username": username, "password": password},
        expected=200,
    )
    client.token = login["access_token"]
    check("auth.login returns a bearer token", bool(client.token))

    _, headers, version = client.call("GET", "/api/v1/system/version")
    check("system version is API major 1", int(str(version["api_version"]).split(".")[0]) == 1)
    required = {
        "auth.login",
        "auth.logout",
        "auth.sessions.list",
        "auth.sessions.revoke",
        "conversations.list",
        "conversations.search",
        "conversations.rename",
        "conversations.delete",
        "conversations.messages.sse",
        "chat.idempotency",
        "devices.list",
        "devices.pause",
        "tasks.list",
        "tasks.approve",
        "tasks.approvals.history",
        "tasks.result.download",
        "tasks.reconcile",
        "controls.emergency",
        "system.diagnostics",
        "notifications.fcm.tokens",
    }
    check("required P6 capabilities are present", required.issubset(set(version["capabilities"])))
    check("correlation id is returned", bool(read_correlation(headers)))

    _, _, me = client.call("GET", "/api/v1/auth/me")
    check("auth.me returns the owner", me["username"] == username)

    # Conversation + chat flows, including idempotent replay and authenticated SSE.
    key_one = str(uuid4())
    _, _, conversation = client.call(
        "POST", "/api/v1/conversations", body={"title": "P6 Android"}, expected=201
    )
    conversation_id = conversation["id"]
    _, _, first = client.call(
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages",
        body={"content": "List enrolled devices"},
        headers={"Idempotency-Key": key_one},
    )
    _, _, replay = client.call(
        "POST",
        f"/api/v1/conversations/{conversation_id}/messages",
        body={"content": "List enrolled devices"},
        headers={"Idempotency-Key": key_one},
    )
    check("chat idempotency replay returns the same assistant message", first["assistant_message"]["id"] == replay["assistant_message"]["id"])
    _, _, detail = client.call("GET", f"/api/v1/conversations/{conversation_id}")
    check("idempotent replay did not duplicate messages", len(detail["messages"]) == 2)

    streamed = client.sse_chat(conversation_id, "Show recent tasks", str(uuid4()))
    check("SSE completes with an assistant response", bool(streamed["assistant_message"]["content"]))
    _, _, detail = client.call("GET", f"/api/v1/conversations/{conversation_id}")
    check("SSE messages are stored in shared history", len(detail["messages"]) == 4)

    _, _, renamed = client.call(
        "PATCH",
        f"/api/v1/conversations/{conversation_id}",
        body={"title": "P6 Android renamed"},
    )
    check("conversation rename", renamed["title"] == "P6 Android renamed")
    _, _, found = client.call("GET", "/api/v1/conversations/search?q=P6%20Android")
    check("conversation search finds the renamed item", any(item["id"] == conversation_id for item in found))

    # Device flows.
    _, _, device = client.call(
        "POST",
        "/api/v1/devices",
        body={"name": "P6 E2E Device", "os": "Windows"},
        expected=201,
    )
    device_id = device["id"]
    _, _, devices = client.call("GET", "/api/v1/devices")
    check("device list includes the new device", any(item["id"] == device_id for item in devices))
    _, _, paused = client.call("POST", f"/api/v1/devices/{device_id}/pause")
    check("device pause is server-reported", paused["status"] == "PAUSED")
    _, _, roots = client.call("GET", f"/api/v1/devices/{device_id}/roots")
    check("device roots endpoint is owner-scoped", isinstance(roots, list))

    # Task flows: read-only, approval-bound change, typed conflict and reconciliation.
    read_plan = {
        "target_device_id": device_id,
        "steps": [{"tool": "files.list_roots", "arguments": {"device_id": device_id}}],
        "risk": "READ_ONLY",
        "requires_approval": False,
        "plan_version": 1,
    }
    _, _, read_task = client.call(
        "POST",
        "/api/v1/tasks",
        body={"plan": read_plan, "request_text": "P6 read-only check"},
        headers={"Idempotency-Key": str(uuid4())},
        expected=201,
    )
    check("read-only task validates without approval", read_task["status"] == "VALIDATED")
    _, _, reconciled = client.call("POST", f"/api/v1/tasks/{read_task['id']}/reconcile")
    check("reconciliation reports an explicit action", bool(reconciled["action"]))
    client.call("GET", f"/api/v1/tasks/{read_task['id']}/result", expected=409)

    change_plan = {
        "target_device_id": device_id,
        "steps": [{"tool": "files.create_folder", "arguments": {"path": "p6-e2e"}}],
        "risk": "LOW_IMPACT_CHANGE",
        "requires_approval": True,
        "plan_version": 1,
    }
    _, _, change_task = client.call(
        "POST",
        "/api/v1/tasks",
        body={"plan": change_plan, "request_text": "P6 approval check"},
        headers={"Idempotency-Key": str(uuid4())},
        expected=201,
    )
    check("risk-bearing task awaits approval", change_task["status"] == "AWAITING_APPROVAL")
    _, _, approved = client.call(
        "POST",
        f"/api/v1/tasks/{change_task['id']}/approve",
        body={"decision": "APPROVED", "expires_in_minutes": 5},
    )
    check("approval queues the exact task", approved["status"] == "QUEUED")
    _, _, task_detail = client.call("GET", f"/api/v1/tasks/{change_task['id']}")
    approvals = task_detail["approvals"]
    check(
        "approval history binds the plan hash",
        any(item["plan_hash"] == task_detail["plan_hash"] and item["decision"] == "APPROVED" for item in approvals),
    )
    client.call(
        "POST",
        f"/api/v1/tasks/{change_task['id']}/approve",
        body={"decision": "APPROVED"},
        expected=409,
    )
    check("stale approval is rejected", True)
    _, _, cancelled = client.call("POST", f"/api/v1/tasks/{change_task['id']}/cancel")
    check("queued task can be cancelled", cancelled["status"] == "CANCELLED")

    # Emergency controls and global pause policy.
    _, _, controls = client.call("GET", "/api/v1/system/controls")
    check("control state reports available categories", isinstance(controls["available_categories"], list))
    try:
        _, _, paused_controls = client.call(
            "PUT",
            "/api/v1/system/controls",
            body={"automation_paused": True},
        )
        check("global pause is reflected by the server", paused_controls["automation_paused"] is True)
        _, _, paused_task = client.call(
            "POST",
            "/api/v1/tasks",
            body={"plan": read_plan, "request_text": "dispatch must be blocked"},
            headers={"Idempotency-Key": str(uuid4())},
            expected=201,
        )
        try:
            client.call("POST", f"/api/v1/tasks/{paused_task['id']}/dispatch")
            raise ApiFailure("global pause did not block dispatch")
        except ApiFailure as error:
            if "AUTOMATION_PAUSED" not in str(error):
                raise
            check("global pause blocks automation dispatch", True)
    finally:
        client.call("PUT", "/api/v1/system/controls", body={"automation_paused": False})

    # Diagnostics, audit, notifications, FCM lifecycle and sessions.
    _, _, diagnostics = client.call("GET", "/api/v1/system/diagnostics")
    check("diagnostics returns a status", diagnostics["status"] in {"ok", "degraded"})
    _, _, overview_tasks = client.call("GET", "/api/v1/tasks")
    check("overview task list is server-derived", isinstance(overview_tasks, list))
    _, _, audit = client.call("GET", "/api/v1/audit/events?limit=20")
    check("audit events are owner-scoped", any(item["event_type"] == "TASK_CREATED" for item in audit))

    _, _, unread = client.call("GET", "/api/v1/notifications/unread-count")
    check("notification unread count is numeric", isinstance(unread["count"], int))
    _, _, notifications = client.call("GET", "/api/v1/notifications")
    check("notification inbox is available", isinstance(notifications, list))
    client.call("POST", "/api/v1/notifications/read-all")
    check("mark all notifications read", True)
    _, _, config = client.call("GET", "/api/v1/notifications/config")
    check("provider status list includes fcm", any(item["name"] == "fcm" for item in config["providers"]))

    fake_fcm_token = "e2e" + secrets.token_hex(40)
    _, _, saved_token = client.call(
        "POST",
        "/api/v1/notifications/fcm-tokens",
        body={"token": fake_fcm_token, "device_label": "P6 Android"},
        expected=201,
    )
    _, _, token_list = client.call("GET", "/api/v1/notifications/fcm-tokens")
    check("FCM token can be registered and listed by id only", any(item["id"] == saved_token["id"] for item in token_list))
    check("FCM token values are never echoed", all("token" not in item for item in token_list))
    client.call("DELETE", f"/api/v1/notifications/fcm-tokens/{saved_token['id']}", expected=204)
    check("FCM token can be revoked", True)

    _, _, sessions = client.call("GET", "/api/v1/auth/sessions")
    current = [item for item in sessions if item["current"]]
    check("current session is marked", len(current) == 1)
    _, _, second_login = client.call(
        "POST",
        "/api/v1/auth/login",
        body={"username": username, "password": password},
    )
    second_token = second_login["access_token"]
    _, _, sessions = client.call("GET", "/api/v1/auth/sessions")
    other = [item for item in sessions if not item["current"]]
    check("second owner session is visible", bool(other))
    client.call("DELETE", f"/api/v1/auth/sessions/{other[0]['id']}", expected=204)
    check("another session can be revoked", True)

    client.call("DELETE", f"/api/v1/conversations/{conversation_id}", expected=204)
    check("conversation delete", True)

    client.call("POST", "/api/v1/auth/logout", expected=204)
    client.token = None
    check("logout succeeds", True)
    client.token = second_token  # Already revoked with the owner session listing.
    client.call("GET", "/api/v1/auth/me", expected=401)
    check("revoked session cannot access owner data", True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="p6-e2e")
    parser.add_argument("--password-env", default="BEAST_P6_E2E_PASSWORD")
    parser.add_argument("--bootstrap", action="store_true")
    parser.add_argument("--database-url", default=os.environ.get("BEAST_DATABASE_URL"))
    args = parser.parse_args()

    password = os.environ.get(args.password_env) or secrets.token_urlsafe(24)
    if args.bootstrap:
        bootstrap_owner(args.username, password, args.database_url)
    run(args.base_url, args.username, password)
    print("P6 real-API R1 flow check passed")


if __name__ == "__main__":
    main()
