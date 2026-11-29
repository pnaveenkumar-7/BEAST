import re
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.models import Device
from app.devices.service import list_allowed_roots, list_devices
from app.domain.enums import ToolRisk
from app.domain.schemas import PlanStep, TaskPlan
from app.planner.schemas import PlanProposal
from app.tools.registry import registry

_DEVICE_TAG = re.compile(
    r"\bdevice:(?:\"([^\"]+)\"|'([^']+)'|([^\s]+))",
    re.IGNORECASE,
)
_ROOT_TAG = re.compile(
    r"\broot:(?:\"([^\"]+)\"|'([^']+)'|([^\s]+))",
    re.IGNORECASE,
)
_MOVE = re.compile(r"^move\s+(.+?)\s+to\s+(.+)$", re.IGNORECASE)
_COPY = re.compile(r"^copy\s+(.+?)\s+to\s+(.+)$", re.IGNORECASE)
_FIND = re.compile(r"^(?:find|search)\s+(.+)$", re.IGNORECASE)
_LIST = re.compile(r"^(?:list|show)\s+(?:all\s+)?files?$", re.IGNORECASE)
_METRICS = re.compile(r"^(?:system\s+)?(?:metrics|status)$", re.IGNORECASE)

HELP = (
    "I can plan read-only searches, file listings, system metrics, and controlled "
    "copy or move operations inside an approved root. "
    "Use device:<id-or-name> and root:<id-or-label> when you have more than one."
)


def _tag_value(match: re.Match[str] | None) -> str | None:
    if match is None:
        return None
    return next((group for group in match.groups() if group), None)


def _extract_tag(pattern: re.Pattern[str], text: str) -> tuple[str | None, str]:
    match = pattern.search(text)
    return _tag_value(match), pattern.sub(" ", text, count=1).strip()


def _safe_relative(value: str) -> str:
    candidate = Path(value.strip().strip("\"'"))
    if candidate.is_absolute() or ".." in candidate.parts or not candidate.parts:
        raise ValueError("paths must be relative and stay inside the approved root")
    return candidate.as_posix()


def _resolve_device(db: Session, owner_id: str, text: str) -> tuple[Device | None, str, str]:
    tag, command = _extract_tag(_DEVICE_TAG, text)
    devices = list_devices(db, owner_id)
    if tag:
        needle = tag.lower()
        matched = next(
            (
                device
                for device in devices
                if device.id.lower() == needle or device.name.lower() == needle
            ),
            None,
        )
        if matched is None:
            return None, command, f"I could not find a device named {tag!r}."
        return matched, command, ""

    if not devices:
        return None, command, "No devices are enrolled yet."
    if len(devices) > 1:
        names = ", ".join(device.name for device in devices)
        return None, command, f"Please specify device:<id-or-name>. Available: {names}."
    return devices[0], command, ""


def _resolve_root_id(db: Session, device: Device, text: str) -> tuple[str | None, str, str]:
    tag, command = _extract_tag(_ROOT_TAG, text)
    roots = list_allowed_roots(db, device)
    enabled = [root for root in roots if root.enabled]
    if tag:
        needle = tag.lower()
        matched = next(
            (
                root
                for root in enabled
                if root.id.lower() == needle or root.label.lower() == needle
            ),
            None,
        )
        if matched is None:
            return None, command, f"I could not find an approved root named {tag!r}."
        return matched.id, command, ""

    if not enabled:
        return None, command, "This device has no approved roots."
    if len(enabled) > 1:
        labels = ", ".join(root.label for root in enabled)
        return None, command, f"Please specify root:<id-or-label>. Available: {labels}."
    return enabled[0].id, command, ""


def _cloud_warnings() -> list[str]:
    settings = get_settings()
    if settings.ai_provider == "none":
        return ["Cloud AI is disabled; this plan came from local command templates."]
    key = settings.ai_api_key.get_secret_value() if settings.ai_api_key else ""
    if not key:
        return ["Cloud AI has no key configured; this plan came from local command templates."]
    return ["Cloud AI is configured but not used for deterministic command templates."]


def _proposal(message: str, **kwargs: Any) -> PlanProposal:
    return PlanProposal(message=message, warnings=_cloud_warnings(), **kwargs)


def build_plan_proposal(db: Session, owner_id: str, text: str) -> PlanProposal:
    """Create a bounded, deterministic plan without invoking a cloud model."""
    device, command, error = _resolve_device(db, owner_id, text)
    if error or device is None:
        return _proposal(error or HELP)

    warnings = _cloud_warnings()

    if _METRICS.fullmatch(command.strip()):
        plan = TaskPlan(
            target_device_id=device.id,
            steps=[
                PlanStep(
                    tool="system.metrics",
                    arguments={"device_id": device.id},
                )
            ],
            risk=ToolRisk.READ_ONLY,
            requires_approval=False,
        )
        return PlanProposal(
            message="I prepared a read-only system metrics check. No approval is required.",
            plan=plan,
            warnings=warnings,
        )

    root_id, command, error = _resolve_root_id(db, device, command)
    if error or root_id is None:
        return _proposal(error or HELP)

    if _LIST.fullmatch(command.strip()):
        plan = TaskPlan(
            target_device_id=device.id,
            steps=[
                PlanStep(
                    tool="files.list",
                    arguments={"device_id": device.id, "root_id": root_id},
                )
            ],
            risk=ToolRisk.READ_ONLY,
            requires_approval=False,
        )
        return PlanProposal(
            message="I prepared a read-only file listing. No approval is required.",
            plan=plan,
            warnings=warnings,
        )

    find_match = _FIND.match(command.strip())
    if find_match:
        query = find_match.group(1).strip().strip("\"'")
        query = re.sub(r"^(?:files?\s+)?(?:named|matching)\s+", "", query, flags=re.IGNORECASE)
        extensions = sorted(set(re.findall(r"\.[A-Za-z0-9]+", query)))
        plan = TaskPlan(
            target_device_id=device.id,
            steps=[
                PlanStep(
                    tool="files.search",
                    arguments={
                        "device_id": device.id,
                        "root_id": root_id,
                        "query": query,
                        "extensions": extensions,
                    },
                )
            ],
            risk=ToolRisk.READ_ONLY,
            requires_approval=False,
        )
        return PlanProposal(
            message=f"I prepared a read-only search for {query!r}. No approval is required.",
            plan=plan,
            warnings=warnings,
        )

    for pattern, tool, verb in (
        (_MOVE, "files.move", "move"),
        (_COPY, "files.copy", "copy"),
    ):
        match = pattern.match(command.strip())
        if match is None:
            continue
        try:
            source = _safe_relative(match.group(1))
            destination = _safe_relative(match.group(2))
        except ValueError as exc:
            return _proposal(f"I cannot plan that change: {exc}")

        operations = [{"action": tool.split(".")[1], "source": source, "destination": destination}]
        risk = registry.get(tool).risk
        plan = TaskPlan(
            target_device_id=device.id,
            steps=[
                PlanStep(
                    tool="files.preview_changes",
                    arguments={
                        "device_id": device.id,
                        "root_id": root_id,
                        "operations": operations,
                    },
                ),
                PlanStep(
                    tool=tool,
                    arguments={
                        "device_id": device.id,
                        "root_id": root_id,
                        "operations": operations,
                    },
                ),
            ],
            risk=risk,
            requires_approval=True,
        )
        return _proposal(
            f"I prepared a preview and {verb} operation from {source!r} to {destination!r}. "
            "Review the preview, then approve before execution.",
            plan=plan,
            preview_operations=operations,
        )

    return _proposal(HELP)
