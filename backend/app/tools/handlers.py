import platform
from collections.abc import Callable
from pathlib import Path
from typing import Any

import psutil
from pydantic import BaseModel, ValidationError

from app.automation.file_tools import (
    delete_files,
    execute_operations,
    file_metadata,
    list_files,
    preview_delete,
    preview_operations,
    search_files,
    undo_operations,
)
from app.core.clock import utcnow
from app.core.errors import BEASTError, NotFoundError
from app.tools.arguments import (
    DeleteArgs,
    ListArgs,
    ListRootsArgs,
    MetadataArgs,
    Operation,
    OperationsArgs,
    RestoreArgs,
    SearchArgs,
    SystemArgs,
    operation_dicts,
)
from app.tools.registry import registry


class ToolExecutionContext:
    def __init__(self, roots: dict[str, Path]) -> None:
        self.roots = roots

    def root(self, root_id: str) -> Path:
        try:
            return self.roots[root_id]
        except KeyError as exc:
            raise NotFoundError(f"Unknown approved root: {root_id}", code="ROOT_NOT_FOUND") from exc


def _validate[T: BaseModel](model: type[T], arguments: dict[str, Any]) -> T:
    try:
        return model.model_validate(arguments)
    except ValidationError as exc:
        raise BEASTError(
            "Invalid tool arguments",
            code="TOOL_ARGUMENT_INVALID",
            status_code=422,
            details={"errors": exc.errors()},
        ) from exc


def _list_roots(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    _validate(ListRootsArgs, args)
    return {
        "roots": [
            {"root_id": root_id, "path": str(path)}
            for root_id, path in sorted(context.roots.items())
        ]
    }


def _list(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(ListArgs, args)
    return list_files(
        context.root(parsed.root_id),
        relative_path=parsed.path,
        query=parsed.query,
        extensions=parsed.extensions,
        max_results=parsed.max_results,
        max_depth=parsed.max_depth,
    )


def _search(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(SearchArgs, args)
    result = search_files(
        context.root(parsed.root_id),
        relative_path=parsed.path,
        query=parsed.query,
        extensions=parsed.extensions,
        max_results=parsed.max_results,
    )
    return {"matches": result["files"]}


def _metadata(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(MetadataArgs, args)
    return file_metadata(context.root(parsed.root_id), path=parsed.path)


def _preview(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(OperationsArgs, args)
    return preview_operations(context.root(parsed.root_id), operation_dicts(parsed))


def _create_folder(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(OperationsArgs, args)
    operations = [
        {"action": "create_folder", "destination": item.destination}
        for item in parsed.operations
    ]
    return execute_operations(context.root(parsed.root_id), operations)


def _change_files(action: str) -> Callable[[dict[str, Any], ToolExecutionContext], dict[str, Any]]:
    def handler(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
        parsed = _validate(OperationsArgs, args)
        operations = [
            {
                "action": action,
                "source": item.source,
                "destination": item.destination,
            }
            for item in parsed.operations
        ]
        return execute_operations(context.root(parsed.root_id), operations)

    return handler


def _preview_delete(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(DeleteArgs, args)
    return preview_delete(
        context.root(parsed.root_id),
        parsed.paths,
        confirm_bulk=parsed.confirm_bulk,
    )


def _delete(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(DeleteArgs, args)
    expected = (
        [item.model_dump() for item in parsed.expected] if parsed.expected is not None else None
    )
    return delete_files(
        context.root(parsed.root_id),
        parsed.paths,
        confirm_bulk=parsed.confirm_bulk,
        expected=expected,
    )


def _restore(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    parsed = _validate(RestoreArgs, args)
    return undo_operations(
        context.root(parsed.root_id),
        [record.model_dump(exclude_none=True) for record in parsed.records],
    )


def _system_metrics(args: dict[str, Any], context: ToolExecutionContext) -> dict[str, Any]:
    _validate(SystemArgs, args)
    memory = psutil.virtual_memory()
    disk = psutil.disk_usage(str(Path.cwd().anchor))
    return {
        "metrics": {
            "cpu_count": psutil.cpu_count(logical=True),
            "cpu_percent": psutil.cpu_percent(interval=0.1),
            "memory_total_bytes": memory.total,
            "memory_available_bytes": memory.available,
            "memory_percent": memory.percent,
            "disk_total_bytes": disk.total,
            "disk_free_bytes": disk.free,
            "platform": platform.system(),
            "recorded_at": utcnow().isoformat(),
        }
    }


_HANDLERS: dict[str, Callable[[dict[str, Any], ToolExecutionContext], dict[str, Any]]] = {
    "files.list_roots": _list_roots,
    "files.list": _list,
    "files.search": _search,
    "files.metadata": _metadata,
    "files.preview_changes": _preview,
    "files.preview_delete": _preview_delete,
    "files.delete": _delete,
    "files.restore": _restore,
    "files.create_folder": _create_folder,
    "files.copy": _change_files("copy"),
    "files.move": _change_files("move"),
    "files.rename": _change_files("rename"),
    "system.metrics": _system_metrics,
}


def execute_tool(
    tool_name: str,
    arguments: dict[str, Any],
    context: ToolExecutionContext,
) -> dict[str, Any]:
    registry.get(tool_name)
    try:
        handler = _HANDLERS[tool_name]
    except KeyError as exc:
        raise NotFoundError(
            f"No handler registered for tool: {tool_name}",
            code="TOOL_HANDLER_NOT_FOUND",
        ) from exc
    return handler(arguments, context)


__all__ = ["Operation", "ToolExecutionContext", "execute_tool"]
