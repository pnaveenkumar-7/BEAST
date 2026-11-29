from pathlib import Path

import pytest

from app.automation.file_tools import (
    execute_operations,
    file_metadata,
    list_files,
    preview_operations,
    undo_operations,
)
from app.automation.path_policy import UnsafePathError, resolve_root, resolve_within_root
from app.core.errors import ConflictError, NotFoundError


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    root_path = tmp_path / "approved"
    (root_path / "archive").mkdir(parents=True)
    (root_path / "notes.txt").write_text("hello", encoding="utf-8")
    (root_path / "report.pdf").write_text("pdf-content", encoding="utf-8")
    (root_path / "archive" / "old.txt").write_text("old", encoding="utf-8")
    return resolve_root(root_path)


def test_list_and_search_only_return_approved_files(root: Path) -> None:
    listed = list_files(root, max_results=10)
    assert {item["name"] for item in listed["files"]} == {
        "notes.txt",
        "report.pdf",
        "old.txt",
    }

    searched = list_files(root, extensions=[".txt"], query="note")
    assert [item["name"] for item in searched["files"]] == ["notes.txt"]


def test_metadata_reports_relative_path(root: Path) -> None:
    metadata = file_metadata(root, path="archive/old.txt")["metadata"]
    assert metadata["path"] == "archive/old.txt"
    assert metadata["size"] == 3


def test_path_traversal_is_denied(root: Path) -> None:
    with pytest.raises(UnsafePathError):
        resolve_within_root(root, "../outside.txt")


def test_absolute_path_outside_root_is_denied(root: Path, tmp_path: Path) -> None:
    with pytest.raises(UnsafePathError):
        resolve_within_root(root, tmp_path / "outside.txt")


def test_symlink_escape_is_denied(root: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    link = root / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on this system")
    with pytest.raises(UnsafePathError):
        resolve_within_root(root, "link.txt")


def test_preview_detects_collision(root: Path) -> None:
    preview = preview_operations(
        root,
        [{"action": "copy", "source": "notes.txt", "destination": "report.pdf"}],
    )
    assert not preview["safe"]
    assert preview["preview"][0]["reason"] == "destination_exists"


def test_move_and_undo(root: Path) -> None:
    operations = [
        {"action": "move", "source": "notes.txt", "destination": "archive/notes.txt"}
    ]
    result = execute_operations(root, operations)
    assert result["succeeded"] == 1
    assert not (root / "notes.txt").exists()
    assert (root / "archive" / "notes.txt").read_text(encoding="utf-8") == "hello"

    undone = undo_operations(root, result["undo"])
    assert undone["succeeded"] == 1
    assert (root / "notes.txt").exists()


def test_collision_execution_is_rejected_before_changes(root: Path) -> None:
    operations = [
        {"action": "copy", "source": "notes.txt", "destination": "report.pdf"}
    ]
    with pytest.raises(ConflictError):
        execute_operations(root, operations)
    assert (root / "notes.txt").read_text(encoding="utf-8") == "hello"


def test_missing_path_raises_not_found(root: Path) -> None:
    with pytest.raises(NotFoundError):
        file_metadata(root, path="missing.txt")
