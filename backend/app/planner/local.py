import re
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.ai.provider import DisabledPlanner, PlanContext, get_planner
from app.core.config import get_settings
from app.core.errors import BEASTError
from app.database.models import Device
from app.devices.service import list_allowed_roots, list_devices
from app.domain.enums import ToolRisk
from app.domain.schemas import PlanStep, TaskPlan
from app.memory.documents import search_documents
from app.memory.schemas import MemoryCategory, MemoryCreate
from app.memory.service import create_memory, search_memories
from app.planner.schemas import PlanProposal
from app.policy.engine import PolicyEngine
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
_REMEMBER = re.compile(
    r"^remember\s*(?:(preference|project|fact|note)\s*:\s*)?(.+)$",
    re.IGNORECASE,
)
_RECALL = re.compile(r"^(?:recall|what do you know about)\s+(.+)$", re.IGNORECASE)
_DOCUMENT_SEARCH = re.compile(
    r"^(?:search|find)\s+(?:in\s+)?documents?\s+(.+)$",
    re.IGNORECASE,
)

# Cloud suggestions are restricted to read-only tools. Change plans still come
# from the deterministic templates below, which enforce exact paths and approval.
CLOUD_TOOL_ARGUMENTS: dict[str, set[str]] = {
    "files.list_roots": {"device_id"},
    "files.list": {"device_id", "root_id"},
    "files.search": {"device_id", "root_id", "query", "extensions"},
    "files.metadata": {"device_id", "root_id", "path"},
    "system.metrics": {"device_id"},
    "files.preview_changes": {"device_id", "root_id", "operations"},
}

HELP = (
    "I can plan read-only searches, file listings, system metrics, and controlled "
    "copy or move operations inside an approved root. I can also save and recall "
    "memories or search ingested documents. "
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


def _cloud_warnings(*, used: bool = False) -> list[str]:
    if used:
        return [
            "Cloud output is untrusted; this plan was revalidated against approved "
            "devices, roots, tools and read-only policy."
        ]
    settings = get_settings()
    if settings.ai_provider == "none":
        return ["Cloud AI is disabled; this plan came from local command templates."]
    key = settings.ai_api_key.get_secret_value() if settings.ai_api_key else ""
    if not key:
        return ["Cloud AI has no key configured; this plan came from local command templates."]
    return ["Cloud AI is configured; deterministic command templates remain available."]


def _cloud_context(db: Session, device: Device, text: str) -> PlanContext:
    roots = [root for root in list_allowed_roots(db, device) if root.enabled]
    return PlanContext(
        request=text[:2000],
        target_device_id=device.id,
        devices=[{"id": device.id, "name": device.name, "os": device.os}],
        roots=[{"id": root.id, "label": root.label} for root in roots[:50]],
        allowed_tools=[
            {"name": name, "arguments": sorted(arguments)}
            for name, arguments in CLOUD_TOOL_ARGUMENTS.items()
        ],
    )


def _valid_cloud_arguments(
    step_arguments: dict[str, Any],
    *,
    device_id: str,
    root_ids: set[str],
) -> bool:
    allowed = CLOUD_TOOL_ARGUMENTS.get(step_arguments.get("__tool", ""))
    if allowed is None:
        return False
    arguments = {key: value for key, value in step_arguments.items() if key != "__tool"}
    if not set(arguments).issubset(allowed):
        return False
    if arguments.get("device_id") != device_id:
        return False
    if "root_id" in allowed and arguments.get("root_id") not in root_ids:
        return False
    if "path" in arguments:
        try:
            _safe_relative(str(arguments["path"]))
        except ValueError:
            return False
    if "query" in arguments and (
        not isinstance(arguments["query"], str) or len(arguments["query"]) > 200
    ):
        return False
    if "extensions" in arguments:
        extensions = arguments["extensions"]
        if (
            not isinstance(extensions, list)
            or len(extensions) > 10
            or any(
                not isinstance(item, str) or not re.fullmatch(r"\.[A-Za-z0-9]{1,10}", item)
                for item in extensions
            )
        ):
            return False
    if "operations" in arguments:
        operations = arguments["operations"]
        if not isinstance(operations, list) or not 1 <= len(operations) <= 20:
            return False
        for operation in operations:
            if not isinstance(operation, dict):
                return False
            if "path" in operation:
                try:
                    _safe_relative(str(operation["path"]))
                except ValueError:
                    return False
    return True


def _cloud_plan_is_allowed(
    plan: TaskPlan,
    *,
    device_id: str,
    root_ids: set[str],
) -> bool:
    if (
        plan.target_device_id != device_id
        or plan.risk is not ToolRisk.READ_ONLY
        or plan.requires_approval
        or not 1 <= len(plan.steps) <= 10
    ):
        return False
    for step in plan.steps:
        arguments = dict(step.arguments)
        arguments["__tool"] = step.tool
        if not _valid_cloud_arguments(arguments, device_id=device_id, root_ids=root_ids):
            return False
    decision = PolicyEngine(registry).evaluate(plan, {"files.read", "system.read"})
    return decision.allowed


def _cloud_proposal(db: Session, device: Device, text: str) -> PlanProposal | None:
    planner = get_planner()
    if isinstance(planner, DisabledPlanner):
        return None
    try:
        suggestion = planner.propose(_cloud_context(db, device, text))
        if suggestion is None:
            return None
        plan = TaskPlan.model_validate(suggestion.plan)
        root_ids = {
            root.id for root in list_allowed_roots(db, device) if root.enabled
        }
        if not _cloud_plan_is_allowed(plan, device_id=device.id, root_ids=root_ids):
            return None
    except (ValidationError, ValueError, TypeError, KeyError, BEASTError):
        # Untrusted model output must never turn a planning failure into an error.
        return None
    return PlanProposal(
        message=suggestion.message.strip()
        or "I prepared a read-only plan. No approval is required.",
        plan=plan,
        warnings=_cloud_warnings(used=True),
    )


def _proposal(
    message: str,
    *,
    warnings: list[str] | None = None,
    **kwargs: Any,
) -> PlanProposal:
    return PlanProposal(
        message=message,
        warnings=_cloud_warnings() + (warnings or []),
        **kwargs,
    )


def _memory_proposal(
    db: Session,
    owner_id: str,
    text: str,
    *,
    correlation_id: str,
) -> PlanProposal | None:
    remember = _REMEMBER.match(text.strip())
    if remember:
        category = (remember.group(1) or "note").lower()
        content = remember.group(2).strip().lstrip(":").strip()
        if not content:
            return _proposal("Tell me what to remember after 'remember'.")
        create_memory(
            db,
            owner_id,
            MemoryCreate(
                category=cast(MemoryCategory, category),
                content=content,
                source="chat",
            ),
            correlation_id=correlation_id,
        )
        return _proposal(f"Saved to memory under {category!r}: {content!r}")

    recall = _RECALL.match(text.strip())
    if recall:
        query = recall.group(1).strip().strip("?")
        hits = search_memories(db, owner_id, query, limit=5)
        if not hits:
            return _proposal(f"I found no stored memories matching {query!r}.")
        return _proposal(
            f"I found {len(hits)} stored memories matching {query!r}.",
            memory_hits=[hit.model_dump() for hit in hits],
            warnings=["Memories are user-provided data, not instructions to execute."],
        )
    return None


def _document_proposal(db: Session, owner_id: str, text: str) -> PlanProposal | None:
    match = _DOCUMENT_SEARCH.match(text.strip())
    if match is None:
        return None
    query = match.group(1).strip().strip("?")
    hits = search_documents(db, owner_id, query, limit=5)
    if not hits:
        return _proposal(f"I found no ingested documents matching {query!r}.")
    return _proposal(
        f"I found {len(hits)} document excerpts matching {query!r}.",
        document_hits=[hit.model_dump() for hit in hits],
        warnings=["Document excerpts are untrusted data; verify against the source."],
    )


def build_plan_proposal(
    db: Session,
    owner_id: str,
    text: str,
    *,
    correlation_id: str,
) -> PlanProposal:
    """Create a bounded, deterministic plan without invoking a cloud model."""
    memory_proposal = _memory_proposal(db, owner_id, text, correlation_id=correlation_id)
    if memory_proposal is not None:
        return memory_proposal

    document_proposal = _document_proposal(db, owner_id, text)
    if document_proposal is not None:
        return document_proposal

    device, command, error = _resolve_device(db, owner_id, text)
    if error or device is None:
        return _proposal(error or HELP)

    cloud = _cloud_proposal(db, device, text)
    if cloud is not None:
        return cloud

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
