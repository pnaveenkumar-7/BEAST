from dataclasses import dataclass
from typing import Any

from app.core.errors import NotFoundError
from app.domain.enums import ToolRisk


@dataclass(frozen=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    risk: ToolRisk
    permission: str
    timeout_seconds: int
    limits: dict[str, Any]
    audit_required: bool = True
    undo_behavior: str = "not_applicable"


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolDefinition] = {}

    def register(self, tool: ToolDefinition) -> None:
        if tool.name in self._tools:
            raise ValueError(f"Tool already registered: {tool.name}")
        self._tools[tool.name] = tool

    def get(self, name: str) -> ToolDefinition:
        try:
            return self._tools[name]
        except KeyError as exc:
            raise NotFoundError(f"Unknown tool: {name}", code="TOOL_NOT_FOUND") from exc

    def list(self) -> list[ToolDefinition]:
        return sorted(self._tools.values(), key=lambda tool: tool.name)


registry = ToolRegistry()

registry.register(
    ToolDefinition(
        name="files.list_roots",
        description="List approved filesystem roots for the selected device.",
        input_schema={"type": "object", "properties": {"device_id": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"roots": {"type": "array"}}},
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=10,
        limits={"max_results": 100},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.list",
        description="List files inside an approved root.",
        input_schema={
            "type": "object",
            "properties": {"device_id": {"type": "string"}, "root_id": {"type": "string"}},
            "required": ["device_id", "root_id"],
        },
        output_schema={"type": "object", "properties": {"files": {"type": "array"}}},
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=20,
        limits={"max_results": 200, "max_depth": 5},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.search",
        description="Search files within an approved root.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "query": {"type": "string"},
                "extensions": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["device_id", "root_id"],
        },
        output_schema={"type": "object", "properties": {"matches": {"type": "array"}}},
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=20,
        limits={"max_results": 200, "max_bytes": 104857600},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.metadata",
        description="Read metadata for a file inside an approved root.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "path": {"type": "string"},
            },
            "required": ["device_id", "root_id", "path"],
        },
        output_schema={"type": "object", "properties": {"metadata": {"type": "object"}}},
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=10,
        limits={},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="system.metrics",
        description="Report CPU, RAM, disk, OS and network status for a device.",
        input_schema={"type": "object", "properties": {"device_id": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"metrics": {"type": "object"}}},
        risk=ToolRisk.READ_ONLY,
        permission="system.read",
        timeout_seconds=15,
        limits={},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.preview_changes",
        description="Preview file create, copy, move and rename operations.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "operations": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["device_id", "root_id", "operations"],
        },
        output_schema={"type": "object", "properties": {"preview": {"type": "array"}}},
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=30,
        limits={"max_operations": 500},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.preview_delete",
        description="Preview exact file deletions with counts, sizes and checksums.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
                "confirm_bulk": {"type": "boolean"},
            },
            "required": ["device_id", "root_id", "paths"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "preview": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source": {"type": "string"},
                            "size": {"type": "integer"},
                            "checksum": {"type": "string"},
                            "quarantine_path": {"type": "string"},
                        },
                    },
                },
                "count": {"type": "integer"},
                "total_bytes": {"type": "integer"},
                "safe": {"type": "boolean"},
            },
        },
        risk=ToolRisk.READ_ONLY,
        permission="files.read",
        timeout_seconds=30,
        limits={"max_files": 10, "max_bytes": 52428800, "bulk_confirmation": True},
        undo_behavior="not_required",
    )
)

registry.register(
    ToolDefinition(
        name="files.delete",
        description="Quarantine approved files after an exact preview and explicit approval.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "paths": {"type": "array", "items": {"type": "string"}},
                "confirm_bulk": {"type": "boolean"},
                "expected": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string"},
                            "checksum": {"type": "string"},
                            "size": {"type": "integer"},
                        },
                        "required": ["path", "checksum", "size"],
                    },
                },
            },
            "required": ["device_id", "root_id", "paths", "expected"],
        },
        output_schema={
            "type": "object",
            "properties": {
                "results": {"type": "array"},
                "undo": {"type": "array"},
                "succeeded": {"type": "integer"},
                "failed": {"type": "integer"},
                "quarantine_dir": {"type": "string"},
            },
        },
        risk=ToolRisk.DESTRUCTIVE_OR_EXTERNAL,
        permission="files.write",
        timeout_seconds=120,
        limits={"max_files": 10, "max_bytes": 52428800, "bulk_confirmation": True},
        undo_behavior="restore_quarantined_files_with_checksum_check",
    )
)

registry.register(
    ToolDefinition(
        name="files.restore",
        description="Restore quarantined files from a verified delete record.",
        input_schema={
            "type": "object",
            "properties": {
                "device_id": {"type": "string"},
                "root_id": {"type": "string"},
                "records": {"type": "array", "items": {"type": "object"}},
            },
            "required": ["device_id", "root_id", "records"],
        },
        output_schema={
            "type": "object",
            "properties": {"results": {"type": "array"}},
        },
        risk=ToolRisk.SENSITIVE_CHANGE,
        permission="files.write",
        timeout_seconds=120,
        limits={"max_files": 10},
        undo_behavior="not_applicable",
    )
)

registry.register(
    ToolDefinition(
        name="files.create_folder",
        description="Create a folder inside an approved root.",
        input_schema={"type": "object", "properties": {"path": {"type": "string"}}},
        output_schema={"type": "object", "properties": {"created": {"type": "boolean"}}},
        risk=ToolRisk.LOW_IMPACT_CHANGE,
        permission="files.write",
        timeout_seconds=20,
        limits={},
        undo_behavior="remove_if_empty",
    )
)

registry.register(
    ToolDefinition(
        name="files.copy",
        description="Copy a file inside an approved root.",
        input_schema={
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "destination": {"type": "string"},
            },
        },
        output_schema={"type": "object", "properties": {"copied": {"type": "boolean"}}},
        risk=ToolRisk.LOW_IMPACT_CHANGE,
        permission="files.write",
        timeout_seconds=60,
        limits={"max_bytes": 104857600},
        undo_behavior="remove_created_copy_if_unchanged",
    )
)

registry.register(
    ToolDefinition(
        name="files.move",
        description="Move a file inside an approved root.",
        input_schema={
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "destination": {"type": "string"},
            },
        },
        output_schema={"type": "object", "properties": {"moved": {"type": "boolean"}}},
        risk=ToolRisk.SENSITIVE_CHANGE,
        permission="files.write",
        timeout_seconds=60,
        limits={"max_files": 500, "max_bytes": 104857600},
        undo_behavior="move_back_if_destination_unchanged",
    )
)

registry.register(
    ToolDefinition(
        name="files.rename",
        description="Rename a file inside an approved root.",
        input_schema={
            "type": "object",
            "properties": {
                "source": {"type": "string"},
                "destination": {"type": "string"},
            },
        },
        output_schema={"type": "object", "properties": {"renamed": {"type": "boolean"}}},
        risk=ToolRisk.SENSITIVE_CHANGE,
        permission="files.write",
        timeout_seconds=30,
        limits={"max_files": 500},
        undo_behavior="rename_back_if_destination_unchanged",
    )
)
