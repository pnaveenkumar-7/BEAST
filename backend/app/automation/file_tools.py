import hashlib
import os
import shutil
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from app.automation.path_policy import (
    UnsafePathError,
    relative_display,
    resolve_within_root,
)
from app.core.errors import ConflictError, NotFoundError

SUPPORTED_OPERATIONS = {"create_folder", "copy", "move", "rename"}


def file_checksum(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _metadata(path: Path, root: Path) -> dict[str, Any]:
    stat = path.stat()
    return {
        "path": relative_display(path, root),
        "name": path.name,
        "type": "directory" if path.is_dir() else "file",
        "size": stat.st_size,
        "modified_at": datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
    }


def list_files(
    root: Path,
    *,
    relative_path: str = ".",
    query: str = "",
    extensions: list[str] | None = None,
    max_results: int = 200,
    max_depth: int = 5,
) -> dict[str, Any]:
    if max_results < 1 or max_results > 500:
        raise ValueError("max_results must be between 1 and 500")
    if max_depth < 0 or max_depth > 20:
        raise ValueError("max_depth must be between 0 and 20")

    start = resolve_within_root(root, relative_path)
    if not start.exists():
        raise NotFoundError("Path not found", code="PATH_NOT_FOUND")
    if start.is_file():
        return {"files": [_metadata(start, root)]}

    normalized_extensions = {
        extension.lower() if extension.startswith(".") else f".{extension.lower()}"
        for extension in (extensions or [])
    }
    matches: list[dict[str, Any]] = []

    for current_dir, dir_names, file_names in os.walk(start, followlinks=False):
        current = Path(current_dir)
        depth = len(current.relative_to(start).parts)
        if depth >= max_depth:
            dir_names.clear()

        for name in list(dir_names) + list(file_names):
            candidate = current / name
            if candidate.is_symlink():
                continue
            try:
                resolved = resolve_within_root(root, candidate)
            except UnsafePathError:
                continue
            if not resolved.exists() or resolved.is_dir():
                continue
            if normalized_extensions and resolved.suffix.lower() not in normalized_extensions:
                continue
            if query and query.lower() not in resolved.name.lower():
                continue
            matches.append(_metadata(resolved, root))
            if len(matches) >= max_results:
                return {"files": matches}

    matches.sort(key=lambda item: item["path"])
    return {"files": matches}


def search_files(
    root: Path,
    *,
    relative_path: str = ".",
    query: str = "",
    extensions: list[str] | None = None,
    max_results: int = 200,
) -> dict[str, Any]:
    return list_files(
        root,
        relative_path=relative_path,
        query=query,
        extensions=extensions,
        max_results=max_results,
    )


def file_metadata(root: Path, *, path: str) -> dict[str, Any]:
    resolved = resolve_within_root(root, path)
    if not resolved.exists():
        raise NotFoundError("File not found", code="PATH_NOT_FOUND")
    return {"metadata": _metadata(resolved, root)}


def _validate_operation(root: Path, operation: dict[str, Any]) -> dict[str, Any]:
    action = operation.get("action")
    if action not in SUPPORTED_OPERATIONS:
        raise ValueError(f"Unsupported operation: {action}")

    source_value = operation.get("source")
    destination_value = operation.get("destination")
    if action != "create_folder" and not source_value:
        raise ValueError("source is required")
    if not destination_value:
        raise ValueError("destination is required")

    source = resolve_within_root(root, str(source_value)) if source_value else None
    destination = resolve_within_root(root, str(destination_value))

    result: dict[str, Any] = {
        "action": action,
        "source": relative_display(source, root) if source else None,
        "destination": relative_display(destination, root),
        "safe": True,
        "reason": "ok",
    }

    if action != "create_folder":
        if source is None or not source.exists():
            result.update(safe=False, reason="source_not_found")
            return result
        if source.is_dir():
            result.update(safe=False, reason="directory_operations_not_supported")
            return result
    if destination.exists():
        result.update(safe=False, reason="destination_exists")
    return result


def preview_operations(
    root: Path,
    operations: list[dict[str, Any]],
    *,
    max_operations: int = 500,
) -> dict[str, Any]:
    if not operations:
        raise ValueError("At least one operation is required")
    if len(operations) > max_operations:
        raise ValueError(f"Too many operations; maximum is {max_operations}")

    previews = [_validate_operation(root, operation) for operation in operations]
    safe = all(item["safe"] for item in previews)
    return {"preview": previews, "safe": safe}


def execute_operations(
    root: Path,
    operations: list[dict[str, Any]],
    *,
    max_operations: int = 500,
) -> dict[str, Any]:
    preview = preview_operations(root, operations, max_operations=max_operations)
    if not preview["safe"]:
        raise ConflictError(
            "Preview found unsafe operations",
            code="UNSAFE_OPERATION_PREVIEW",
            details={"preview": preview["preview"]},
        )

    results: list[dict[str, Any]] = []
    undo_records: list[dict[str, Any]] = []

    for operation, checked in zip(operations, preview["preview"], strict=True):
        action = checked["action"]
        source = (
            resolve_within_root(root, str(operation["source"]))
            if operation.get("source")
            else None
        )
        destination = resolve_within_root(root, str(operation["destination"]))
        if destination.exists():
            results.append({**checked, "status": "FAILED", "error": "destination_exists"})
            continue

        try:
            if action == "create_folder":
                destination.mkdir(parents=True, exist_ok=False)
                undo_records.append({"action": "remove_folder", "path": checked["destination"]})
            elif action == "copy":
                if source is None or not source.is_file():
                    raise NotFoundError("Source file not found", code="PATH_NOT_FOUND")
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source, destination)
                undo_records.append(
                    {
                        "action": "remove_file",
                        "path": checked["destination"],
                        "checksum": file_checksum(destination),
                    }
                )
            elif action in {"move", "rename"}:
                if source is None or not source.is_file():
                    raise NotFoundError("Source file not found", code="PATH_NOT_FOUND")
                checksum = file_checksum(source)
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source), str(destination))
                undo_records.append(
                    {
                        "action": "move_back",
                        "source": checked["destination"],
                        "destination": checked["source"],
                        "checksum": checksum,
                    }
                )

            results.append({**checked, "status": "SUCCEEDED", "error": None})
        except Exception as exc:  # noqa: BLE001 - per-item failure must be reported
            results.append({**checked, "status": "FAILED", "error": str(exc)})

    succeeded = sum(1 for item in results if item["status"] == "SUCCEEDED")
    return {
        "results": results,
        "undo": undo_records,
        "succeeded": succeeded,
        "failed": len(results) - succeeded,
    }


def undo_operations(root: Path, undo_records: list[dict[str, Any]]) -> dict[str, Any]:
    results: list[dict[str, Any]] = []

    for record in reversed(undo_records):
        action = record["action"]
        try:
            if action == "remove_folder":
                target = resolve_within_root(root, record["path"])
                target.rmdir()
            elif action == "remove_file":
                target = resolve_within_root(root, record["path"])
                if target.exists() and file_checksum(target) != record.get("checksum"):
                    raise ConflictError("Created file changed; undo refused", code="UNDO_UNSAFE")
                target.unlink(missing_ok=True)
            elif action == "move_back":
                source = resolve_within_root(root, record["source"])
                destination = resolve_within_root(root, record["destination"])
                if not source.is_file():
                    raise NotFoundError("Moved file not found", code="PATH_NOT_FOUND")
                if file_checksum(source) != record.get("checksum"):
                    raise ConflictError("Moved file changed; undo refused", code="UNDO_UNSAFE")
                if destination.exists():
                    raise ConflictError(
                        "Original path is occupied; undo refused",
                        code="UNDO_UNSAFE",
                    )
                shutil.move(str(source), str(destination))
            else:
                raise ValueError(f"Unsupported undo action: {action}")
            results.append({"action": action, "status": "SUCCEEDED", "error": None})
        except Exception as exc:  # noqa: BLE001 - per-item failure must be reported
            results.append({"action": action, "status": "FAILED", "error": str(exc)})

    succeeded = sum(1 for item in results if item["status"] == "SUCCEEDED")
    return {"results": results, "succeeded": succeeded, "failed": len(results) - succeeded}
