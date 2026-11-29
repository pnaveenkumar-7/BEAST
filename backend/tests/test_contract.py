import json
import re
from pathlib import Path

from scripts.generate_contracts import (
    build_schema,
    contract_text,
    kotlin_text,
    routes,
    routes_text,
    typescript_text,
)

ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = ROOT / "contracts" / "openapi.json"
ROUTES_PATH = ROOT / "contracts" / "client_routes.json"
TYPESCRIPT_PATH = ROOT / "clients" / "shared" / "typescript" / "src" / "generated" / "api.ts"
KOTLIN_PATH = (
    ROOT
    / "clients"
    / "shared"
    / "kotlin"
    / "src"
    / "main"
    / "kotlin"
    / "beast"
    / "generated"
    / "ApiModels.kt"
)

CRITICAL_ROUTES = {
    "DELETE /api/v1/auth/sessions/{session_id}",
    "DELETE /api/v1/conversations/{conversation_id}",
    "DELETE /api/v1/documents/{document_id}",
    "DELETE /api/v1/memories/{memory_id}",
    "DELETE /api/v1/notes/{note_id}",
    "DELETE /api/v1/notifications/fcm-tokens/{token_id}",
    "DELETE /api/v1/notifications/subscriptions/{subscription_id}",
    "DELETE /api/v1/notifications/{notification_id}",
    "DELETE /api/v1/reminders/{reminder_id}",
    "DELETE /api/v1/workflows/{workflow_id}",
    "GET /health",
    "GET /api/v1/agent/jobs/next",
    "GET /api/v1/ai/status",
    "GET /api/v1/audit/events",
    "GET /api/v1/auth/me",
    "GET /api/v1/auth/sessions",
    "GET /api/v1/conversations",
    "GET /api/v1/conversations/search",
    "GET /api/v1/conversations/{conversation_id}",
    "GET /api/v1/devices",
    "GET /api/v1/devices/{device_id}",
    "GET /api/v1/devices/{device_id}/roots",
    "GET /api/v1/documents",
    "GET /api/v1/documents/search",
    "GET /api/v1/documents/{document_id}",
    "GET /api/v1/integrations",
    "GET /api/v1/memories",
    "GET /api/v1/memories/search",
    "GET /api/v1/memories/{memory_id}",
    "GET /api/v1/notes",
    "GET /api/v1/notes/{note_id}",
    "GET /api/v1/notifications",
    "GET /api/v1/notifications/config",
    "GET /api/v1/notifications/fcm-tokens",
    "GET /api/v1/notifications/subscriptions",
    "GET /api/v1/notifications/unread-count",
    "GET /api/v1/reminders",
    "GET /api/v1/reminders/{reminder_id}",
    "GET /api/v1/system/controls",
    "GET /api/v1/system/diagnostics",
    "GET /api/v1/system/health",
    "GET /api/v1/system/version",
    "GET /api/v1/tasks",
    "GET /api/v1/tasks/{task_id}",
    "GET /api/v1/tasks/{task_id}/result",
    "GET /api/v1/tools",
    "GET /api/v1/voice/status",
    "GET /api/v1/workflows",
    "GET /api/v1/workflows/{workflow_id}",
    "GET /api/v1/workflows/{workflow_id}/runs",
    "PATCH /api/v1/conversations/{conversation_id}",
    "PATCH /api/v1/memories/{memory_id}",
    "PATCH /api/v1/notes/{note_id}",
    "PATCH /api/v1/reminders/{reminder_id}",
    "POST /api/v1/agent/enrol",
    "POST /api/v1/agent/heartbeat",
    "POST /api/v1/agent/jobs/{job_id}/ack",
    "POST /api/v1/agent/jobs/{job_id}/result",
    "POST /api/v1/auth/login",
    "POST /api/v1/auth/logout",
    "POST /api/v1/conversations",
    "POST /api/v1/conversations/{conversation_id}/messages",
    "POST /api/v1/devices",
    "POST /api/v1/devices/enrolment-codes",
    "POST /api/v1/devices/{device_id}/pause",
    "POST /api/v1/devices/{device_id}/revoke",
    "POST /api/v1/devices/{device_id}/roots",
    "POST /api/v1/documents",
    "POST /api/v1/documents/upload",
    "POST /api/v1/integrations/{provider_id}/preview",
    "POST /api/v1/memories",
    "POST /api/v1/notes",
    "POST /api/v1/notifications/fcm-tokens",
    "POST /api/v1/notifications/read-all",
    "POST /api/v1/notifications/subscriptions",
    "POST /api/v1/notifications/{notification_id}/read",
    "POST /api/v1/reminders",
    "POST /api/v1/reminders/{reminder_id}/cancel",
    "POST /api/v1/reminders/{reminder_id}/complete",
    "POST /api/v1/tasks",
    "POST /api/v1/tasks/{task_id}/approve",
    "POST /api/v1/tasks/{task_id}/cancel",
    "POST /api/v1/tasks/{task_id}/dispatch",
    "POST /api/v1/tasks/{task_id}/execute",
    "POST /api/v1/tasks/{task_id}/reconcile",
    "POST /api/v1/tasks/{task_id}/reject",
    "POST /api/v1/tools/preview",
    "POST /api/v1/tools/preview-delete",
    "POST /api/v1/workflows",
    "POST /api/v1/workflows/{workflow_id}/disable",
    "POST /api/v1/workflows/{workflow_id}/enable",
    "PUT /api/v1/system/controls",
}

CRITICAL_SCHEMAS = {
    "AuditEventResponse",
    "DeleteArgs",
    "FcmTokenResponse",
    "NotificationConfigResponse",
    "SystemVersionResponse",
    "TaskPlan",
    "TaskReconciliationResponse",
    "TaskResponse",
    "WorkflowRunResponse",
}


def test_committed_contract_matches_live_app() -> None:
    assert CONTRACT_PATH.read_text(encoding="utf-8") == contract_text(build_schema())


def test_client_routes_match_contract_and_cover_critical_paths() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    committed = json.loads(ROUTES_PATH.read_text(encoding="utf-8"))
    assert committed == routes(contract)
    assert committed == routes(build_schema())
    assert set(committed) >= CRITICAL_ROUTES
    assert ROUTES_PATH.read_text(encoding="utf-8") == routes_text(contract)


def test_generated_models_cover_every_contract_schema() -> None:
    contract = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    schemas = set(contract["components"]["schemas"])
    typescript = TYPESCRIPT_PATH.read_text(encoding="utf-8")
    kotlin = KOTLIN_PATH.read_text(encoding="utf-8")
    ts_names = set(re.findall(r"^export (?:interface|type) ([A-Za-z0-9_]+)", typescript, re.M))
    kotlin_names = set(re.findall(r"^(?:data class|enum class) ([A-Za-z0-9_]+)", kotlin, re.M))
    assert ts_names == schemas
    assert kotlin_names == schemas
    assert schemas >= CRITICAL_SCHEMAS


def test_generated_model_files_are_current() -> None:
    schema = build_schema()
    assert TYPESCRIPT_PATH.read_text(encoding="utf-8") == typescript_text(schema)
    assert KOTLIN_PATH.read_text(encoding="utf-8") == kotlin_text(schema)
