from pathlib import Path

from app.core.errors import BEASTError


class UnsafePathError(BEASTError):
    status_code = 400
    code = "UNSAFE_PATH"


def resolve_root(path: str | Path) -> Path:
    """Resolve and validate an approved root directory."""
    candidate = Path(path).expanduser().resolve(strict=True)
    if not candidate.is_dir():
        raise UnsafePathError("Approved root must be a directory")
    return candidate


def assert_no_symlink(path: Path, root: Path) -> None:
    """Reject symlinks below the approved root, including the target itself."""
    current = path
    while current != root:
        if current.is_symlink():
            raise UnsafePathError(f"Symlink is not allowed: {current.name}")
        parent = current.parent
        if parent == current:
            break
        current = parent


def resolve_within_root(root: Path, relative_path: str | Path) -> Path:
    """Resolve a supplied path and prove it remains inside the approved root."""
    supplied = Path(relative_path)
    resolved = (
        supplied.expanduser().resolve(strict=False)
        if supplied.is_absolute()
        else (root / supplied).resolve(strict=False)
    )
    if not resolved.is_relative_to(root):
        raise UnsafePathError("Path escapes the approved root")
    assert_no_symlink(resolved, root)
    return resolved


def relative_display(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()
