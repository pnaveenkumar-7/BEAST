"""Minimal BEAST device agent.

The agent polls the server over HTTPS, verifies the dispatched plan hash, executes
only registered tools against locally approved roots, and reports results. The
agent credential is read from a protected file or an environment variable; it is
never accepted as a command-line argument.
"""

from __future__ import annotations

import argparse
import json
import os
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import httpx

from app.automation.path_policy import resolve_root
from app.core.security import hash_canonical_object
from app.domain.enums import ToolRisk
from app.domain.schemas import TaskPlan
from app.policy.engine import APPROVAL_REQUIRED_RISKS, PolicyEngine
from app.tools.handlers import ToolExecutionContext, execute_tool
from app.tools.registry import registry

API_PREFIX = "/api/v1"
DEFAULT_CAPABILITIES = ("files.read", "files.write", "system.read")


def log(message: str) -> None:
    print(f"BEAST agent: {message}", flush=True)


def validate_server_url(url: str) -> str:
    base = url.rstrip("/")
    parsed = urlparse(base)
    local_hosts = {"localhost", "127.0.0.1", "::1"}
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Server URL must be an http(s) URL with a host")
    if parsed.scheme == "http" and parsed.hostname not in local_hosts:
        raise ValueError("Remote agents must use HTTPS")
    return base


def write_credential(path: Path, credential: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(credential.strip() + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        log("Could not restrict credential file permissions; inspect it manually")


def load_credential(args: argparse.Namespace) -> str:
    if args.credential_file:
        path = Path(args.credential_file).expanduser()
        if not path.is_file():
            raise ValueError(f"Credential file not found: {path}")
        credential = path.read_text(encoding="utf-8").strip()
    else:
        credential = os.environ.get("BEAST_AGENT_CREDENTIAL", "").strip()
    if not credential:
        raise ValueError(
            "Provide --credential-file or set BEAST_AGENT_CREDENTIAL; "
            "enrol first with --enrol-code"
        )
    return credential


def load_roots(args: argparse.Namespace) -> dict[str, Path]:
    raw = args.roots
    if args.roots_file:
        raw = Path(args.roots_file).expanduser().read_text(encoding="utf-8")
    if not raw:
        raise ValueError("Provide --roots with a JSON object or --roots-file")

    config = json.loads(raw)
    if not isinstance(config, dict) or not config:
        raise ValueError("Roots config must be a non-empty JSON object")

    roots: dict[str, Path] = {}
    for root_id, path_value in config.items():
        if not isinstance(root_id, str) or not isinstance(path_value, str):
            raise ValueError("Roots config must map string ids to string paths")
        roots[root_id] = resolve_root(path_value)
    return roots


def enrol(args: argparse.Namespace, base_url: str) -> None:
    if not args.credential_file:
        raise ValueError("--enrol requires --credential-file")
    code = os.environ.get("BEAST_ENROL_CODE", "").strip()
    if not code:
        raise ValueError("Set BEAST_ENROL_CODE in the environment to enrol")
    with httpx.Client(base_url=base_url, timeout=30.0) as client:
        response = client.post(
            f"{API_PREFIX}/agent/enrol",
            json={
                "code": code,
                "name": args.name,
                "os": args.os,
                "agent_version": args.agent_version,
                "capabilities": list(DEFAULT_CAPABILITIES),
            },
        )
        response.raise_for_status()
        payload = response.json()
    write_credential(Path(args.credential_file).expanduser(), payload["credential"])
    log(f"Enrolled device {payload['device_id']}; credential saved to {args.credential_file}")


def verify_plan(payload: dict[str, Any]) -> TaskPlan:
    plan = TaskPlan.model_validate(payload.get("plan"))
    actual_hash = hash_canonical_object(plan.model_dump(mode="json"))
    if actual_hash != payload.get("plan_hash"):
        raise ValueError("Dispatched plan hash does not match its contents")

    policy = PolicyEngine(registry)
    effective_risk = policy.effective_risk(plan)
    if effective_risk is ToolRisk.PROHIBITED:
        raise ValueError("Dispatched plan contains a prohibited tool")
    if effective_risk is not plan.risk:
        raise ValueError("Dispatched plan risk does not match its tools")
    if plan.requires_approval != (effective_risk in APPROVAL_REQUIRED_RISKS):
        raise ValueError("Dispatched plan approval flag is invalid")
    return plan


def execute_job(
    client: httpx.Client,
    job: dict[str, Any],
    context: ToolExecutionContext,
) -> None:
    job_id = job["id"]
    log(f"Executing job {job_id}")
    ack = client.post(f"{API_PREFIX}/agent/jobs/{job_id}/ack")
    ack.raise_for_status()

    payload = job.get("payload_json") or {}
    steps: list[dict[str, Any]] = []
    failed = False
    try:
        plan = verify_plan(payload)
        for step_no, step in enumerate(plan.steps, start=1):
            try:
                result = execute_tool(step.tool, step.arguments, context)
                steps.append(
                    {
                        "step_no": step_no,
                        "tool": step.tool,
                        "status": "SUCCEEDED",
                        "result": result,
                    }
                )
            except Exception as exc:  # noqa: BLE001 - report per-step failures
                failed = True
                steps.append(
                    {
                        "step_no": step_no,
                        "tool": step.tool,
                        "status": "FAILED",
                        "error": str(exc),
                    }
                )
                break
        risk = plan.risk.value
    except Exception as exc:  # noqa: BLE001 - invalid plans are reported as failures
        failed = True
        risk = "UNKNOWN"
        steps.append({"step_no": 0, "tool": "plan", "status": "FAILED", "error": str(exc)})

    result_response = client.post(
        f"{API_PREFIX}/agent/jobs/{job_id}/result",
        json={
            "status": "FAILED" if failed else "SUCCEEDED",
            "result": {"steps": steps, "policy_risk": risk},
        },
    )
    result_response.raise_for_status()
    log(f"Job {job_id} reported as {'FAILED' if failed else 'SUCCEEDED'}")


def run(args: argparse.Namespace) -> None:
    base_url = validate_server_url(args.server_url)
    if args.enrol:
        enrol(args, base_url)
        return

    credential = load_credential(args)
    roots = load_roots(args)
    context = ToolExecutionContext(roots)
    headers = {"Authorization": f"Bearer {credential}"}

    log(f"Polling {base_url} with {len(roots)} approved root(s)")
    with httpx.Client(base_url=base_url, headers=headers, timeout=30.0) as client:
        while True:
            try:
                heartbeat = client.post(
                    f"{API_PREFIX}/agent/heartbeat",
                    json={
                        "agent_version": args.agent_version,
                        "capabilities": list(DEFAULT_CAPABILITIES),
                    },
                )
                heartbeat.raise_for_status()

                response = client.get(f"{API_PREFIX}/agent/jobs/next")
                response.raise_for_status()
                job = response.json()
                if job is not None:
                    execute_job(client, job, context)
                    continue
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code in {401, 403}:
                    raise SystemExit(
                        "BEAST rejected the device credential; re-enrol or resume the device"
                    ) from exc
                log(f"Server error: {exc.response.status_code}")
            except Exception as exc:  # noqa: BLE001 - keep polling after transient failures
                log(f"Polling error: {exc}")
            time.sleep(args.poll_seconds)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="BEAST Windows device agent")
    parser.add_argument("--server-url", required=True, help="BEAST server base URL")
    parser.add_argument("--agent-version", default="0.1.0")
    parser.add_argument("--name", default="Windows Agent")
    parser.add_argument("--os", default="Windows")
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=5.0,
        help="Delay between polls when no job is available",
    )
    parser.add_argument("--credential-file", help="Protected file holding the device credential")
    parser.add_argument(
        "--enrol",
        action="store_true",
        help="Enrol and exit; supply the code via BEAST_ENROL_CODE",
    )
    parser.add_argument("--roots", help="JSON object mapping root ids to local directories")
    parser.add_argument("--roots-file", help="File containing the roots JSON object")
    return parser


def main() -> None:
    args = build_parser().parse_args()
    if args.poll_seconds < 1:
        raise SystemExit("--poll-seconds must be at least 1")
    try:
        run(args)
    except (ValueError, json.JSONDecodeError, httpx.HTTPError) as exc:
        raise SystemExit(str(exc)) from exc


if __name__ == "__main__":
    main()
