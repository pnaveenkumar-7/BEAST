from app.domain.enums import ToolRisk
from app.tools.registry import registry


def test_initial_tools_are_registered() -> None:
    names = {tool.name for tool in registry.list()}
    assert {
        "files.list_roots",
        "files.list",
        "files.search",
        "files.metadata",
        "system.metrics",
        "files.preview_changes",
        "files.create_folder",
        "files.copy",
        "files.move",
        "files.rename",
    } <= names


def test_every_tool_declares_safety_contract() -> None:
    for tool in registry.list():
        assert tool.description
        assert tool.input_schema
        assert tool.output_schema
        assert tool.permission
        assert tool.timeout_seconds > 0
        assert tool.limits is not None
        assert tool.undo_behavior


def test_prohibited_tools_are_not_registered() -> None:
    assert all(tool.risk is not ToolRisk.PROHIBITED for tool in registry.list())
    assert all("shell" not in tool.name for tool in registry.list())
