from pathlib import Path

import pytest

from scripts.check_dependencies import check_installed_dependencies, main


def test_real_project_constraints_are_installed() -> None:
    result = check_installed_dependencies()
    assert result["ok"] is True
    assert result["compliant"] > 0
    assert result["missing"] == []
    assert result["mismatched"] == []


def test_checker_reports_missing_and_mismatched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    config = tmp_path / "pyproject.toml"
    config.write_text(
        '[project]\ndependencies = ["definitely-not-a-real-package>=1", "packaging>=99"]\n'
        '[project.optional-dependencies]\ndev = ["pytest>=8,<9"]\n',
        encoding="utf-8",
    )
    result = check_installed_dependencies(config)
    assert result["ok"] is False
    assert result["missing"] == ["definitely-not-a-real-package>=1"]
    assert result["mismatched"][0]["reason"] == "outside_pinned_range"
    assert result["compliant"] == 1

    monkeypatch.setattr("scripts.check_dependencies.PYPROJECT_PATH", config)
    assert main() == 1
