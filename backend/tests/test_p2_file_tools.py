from pathlib import Path

import pytest

from app.automation.file_tools import (
    delete_files,
    preview_delete,
    undo_operations,
)
from app.automation.path_policy import UnsafePathError, resolve_root, resolve_within_root
from app.core.errors import BEASTError


def expectations(preview: dict[str, object]) -> list[dict[str, object]]:
    items = preview["preview"]
    assert isinstance(items, list)
    return [
        {
            "path": item["source"],
            "checksum": item["checksum"],
            "size": item["size"],
        }
        for item in items
    ]


@pytest.fixture()
def root(tmp_path: Path) -> Path:
    approved = tmp_path / "approved"
    approved.mkdir()
    (approved / "keep.txt").write_text("keep me", encoding="utf-8")
    (approved / "delete.txt").write_text("delete me", encoding="utf-8")
    return resolve_root(approved)


def test_delete_preview_reports_count_size_and_checksum(root: Path) -> None:
    preview = preview_delete(root, ["delete.txt"])
    assert preview["safe"] is True
    assert preview["count"] == 1
    assert preview["total_bytes"] == len("delete me")
    assert preview["preview"][0]["checksum"]
    assert preview["preview"][0]["quarantine_path"].startswith(".beast-quarantine/")


def test_bulk_delete_requires_explicit_confirmation(root: Path) -> None:
    (root / "second.txt").write_text("second", encoding="utf-8")
    with pytest.raises(BEASTError) as denied:
        preview_delete(root, ["delete.txt", "second.txt"])
    assert denied.value.code == "BULK_DELETE_CONFIRMATION_REQUIRED"

    preview = preview_delete(
        root, ["delete.txt", "second.txt"], confirm_bulk=True
    )
    assert preview["safe"] is True
    assert preview["bulk"] is True
    assert preview["count"] == 2


def test_delete_requires_exact_preview_evidence(root: Path) -> None:
    with pytest.raises(BEASTError) as denied:
        delete_files(root, ["delete.txt"])
    assert denied.value.code == "DELETE_PREVIEW_REQUIRED"
    assert (root / "delete.txt").exists()


def test_delete_quarantines_and_restores_with_checksum(root: Path) -> None:
    original = (root / "delete.txt").read_text(encoding="utf-8")
    expected = expectations(preview_delete(root, ["delete.txt"]))
    result = delete_files(root, ["delete.txt"], expected=expected)
    assert result["succeeded"] == 1
    assert result["failed"] == 0
    assert not (root / "delete.txt").exists()

    quarantined = root / result["results"][0]["quarantine_path"]
    assert quarantined.read_text(encoding="utf-8") == original
    assert result["undo"][0]["action"] == "restore_quarantine"

    restored = undo_operations(root, result["undo"])
    assert restored["succeeded"] == 1
    assert (root / "delete.txt").read_text(encoding="utf-8") == original
    assert not quarantined.exists()


def test_stale_preview_is_refused(root: Path) -> None:
    (root / "delete.txt").write_text("changed", encoding="utf-8")
    preview = preview_delete(root, ["delete.txt"])
    expected = expectations(preview)
    (root / "delete.txt").write_text("attacker changed this", encoding="utf-8")
    with pytest.raises(BEASTError) as denied:
        delete_files(root, ["delete.txt"], expected=expected)
    assert denied.value.code == "DELETE_PREVIEW_STALE"
    assert (root / "delete.txt").read_text(encoding="utf-8") == "attacker changed this"


def test_delete_rejects_traversal_and_symlink_targets(
    root: Path, tmp_path: Path
) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("secret", encoding="utf-8")
    with pytest.raises(UnsafePathError):
        preview_delete(root, ["../outside.txt"])

    link = root / "link.txt"
    try:
        link.symlink_to(outside)
    except OSError:
        pytest.skip("Symlink creation requires elevated privileges on this system")
    with pytest.raises(UnsafePathError):
        preview_delete(root, ["link.txt"])
    with pytest.raises(UnsafePathError):
        resolve_within_root(root, "link.txt")
