from pathlib import Path

import pytest

from app.automation.path_policy import resolve_root
from app.core.errors import BEASTError
from app.tools.handlers import ToolExecutionContext, execute_tool


@pytest.fixture()
def context(tmp_path: Path) -> ToolExecutionContext:
    root = tmp_path / "test-root"
    root.mkdir()
    (root / "sample.txt").write_text("sample", encoding="utf-8")
    return ToolExecutionContext({"test-root": resolve_root(root)})


def test_search_handler(context: ToolExecutionContext) -> None:
    result = execute_tool(
        "files.search",
        {"device_id": "device-1", "root_id": "test-root", "query": "sample"},
        context,
    )
    assert [item["name"] for item in result["matches"]] == ["sample.txt"]


def test_system_metrics_handler(context: ToolExecutionContext) -> None:
    result = execute_tool("system.metrics", {"device_id": "device-1"}, context)
    assert result["metrics"]["cpu_count"] >= 1


def test_invalid_arguments_are_rejected(context: ToolExecutionContext) -> None:
    with pytest.raises(BEASTError) as exc:
        execute_tool("files.search", {"device_id": "device-1"}, context)
    assert exc.value.code == "TOOL_ARGUMENT_INVALID"


def test_unknown_root_is_rejected(context: ToolExecutionContext) -> None:
    with pytest.raises(BEASTError) as exc:
        execute_tool("files.list", {"device_id": "device-1", "root_id": "missing"}, context)
    assert exc.value.code == "ROOT_NOT_FOUND"
