"""Verify installed package versions against the pinned project constraints."""

from __future__ import annotations

import json
import tomllib
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

from packaging.requirements import Requirement
from packaging.version import InvalidVersion, Version

PYPROJECT_PATH = Path(__file__).resolve().parents[1] / "pyproject.toml"


def check_installed_dependencies(path: Path = PYPROJECT_PATH) -> dict[str, Any]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    requirements = list(data.get("project", {}).get("dependencies", []))
    requirements.extend(
        data.get("project", {}).get("optional-dependencies", {}).get("dev", [])
    )

    compliant: list[str] = []
    missing: list[str] = []
    mismatched: list[dict[str, str]] = []

    for raw in requirements:
        requirement = Requirement(raw)
        try:
            installed_raw = version(requirement.name)
        except PackageNotFoundError:
            missing.append(raw)
            continue
        try:
            installed = Version(installed_raw)
        except InvalidVersion:
            mismatched.append(
                {
                    "requirement": raw,
                    "installed": installed_raw,
                    "reason": "unparseable_version",
                }
            )
            continue
        if installed in requirement.specifier:
            compliant.append(raw)
        else:
            mismatched.append(
                {
                    "requirement": raw,
                    "installed": installed_raw,
                    "reason": "outside_pinned_range",
                }
            )

    return {
        "ok": not missing and not mismatched,
        "compliant": len(compliant),
        "missing": missing,
        "mismatched": mismatched,
    }


def main() -> int:
    result = check_installed_dependencies(PYPROJECT_PATH)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
