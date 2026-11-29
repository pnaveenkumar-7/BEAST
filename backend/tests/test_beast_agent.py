import json
from argparse import Namespace
from pathlib import Path

import pytest

from app.core.security import hash_canonical_object
from app.domain.enums import ToolRisk
from app.domain.schemas import PlanStep, TaskPlan
from scripts.beast_agent import load_roots, validate_server_url, verify_plan


def test_remote_http_server_url_is_rejected() -> None:
    with pytest.raises(ValueError):
        validate_server_url("http://example.com")


def test_local_http_server_url_is_allowed() -> None:
    assert validate_server_url("http://localhost:8000/") == "http://localhost:8000"


def test_roots_config_must_contain_existing_directories(tmp_path: Path) -> None:
    root = tmp_path / "approved"
    root.mkdir()
    args = Namespace(roots=json.dumps({"docs": str(root)}), roots_file=None)
    roots = load_roots(args)
    assert roots == {"docs": root.resolve()}


def test_verify_plan_accepts_matching_hash() -> None:
    plan = TaskPlan(
        target_device_id="device-1",
        steps=[PlanStep(tool="files.search", arguments={"device_id": "device-1"})],
        risk=ToolRisk.READ_ONLY,
        requires_approval=False,
    )
    payload = {
        "plan": plan.model_dump(mode="json"),
        "plan_hash": hash_canonical_object(plan.model_dump(mode="json")),
    }
    assert verify_plan(payload) == plan


def test_verify_plan_rejects_tampered_hash() -> None:
    plan = TaskPlan(
        target_device_id="device-1",
        steps=[PlanStep(tool="files.search", arguments={"device_id": "device-1"})],
        risk=ToolRisk.READ_ONLY,
    )
    payload = {
        "plan": plan.model_dump(mode="json"),
        "plan_hash": "0" * 64,
    }
    with pytest.raises(ValueError, match="hash"):
        verify_plan(payload)
