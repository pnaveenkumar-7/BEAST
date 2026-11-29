import hashlib
import json
import os
import shutil
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy.engine import make_url

from app.core.clock import utcnow
from app.core.config import Settings, get_settings
from app.core.errors import BEASTError


def _resolve_path(path: Path) -> Path:
    return path if path.is_absolute() else (Path.cwd() / path).resolve()


def sqlite_database_path(database_url: str | None = None) -> Path:
    settings = get_settings() if database_url is None else None
    url = make_url(database_url if database_url is not None else settings.database_url)  # type: ignore[union-attr]
    if url.get_backend_name() != "sqlite" or not url.database or url.database == ":memory:":
        raise BEASTError(
            "Backup and restore currently support file-backed SQLite databases only",
            code="BACKUP_UNSUPPORTED_DATABASE",
            status_code=400,
        )
    return _resolve_path(Path(url.database))


def _table_exists(connection: sqlite3.Connection, name: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?", (name,)
    ).fetchone()
    return row is not None


def inspect_database(path: Path) -> dict[str, object]:
    if not path.is_file():
        raise BEASTError("Database file not found", code="BACKUP_NOT_FOUND", status_code=404)
    with closing(sqlite3.connect(str(path))) as connection:
        check = connection.execute("PRAGMA quick_check").fetchone()
        if not check or check[0] != "ok":
            raise BEASTError(
                "Database integrity check failed",
                code="BACKUP_INTEGRITY_FAILED",
                status_code=400,
            )
        if not _table_exists(connection, "users") or not _table_exists(
            connection, "alembic_version"
        ):
            raise BEASTError(
                "Database schema is incomplete",
                code="BACKUP_SCHEMA_INVALID",
                status_code=400,
            )
        revision_row = connection.execute(
            "SELECT version_num FROM alembic_version LIMIT 1"
        ).fetchone()
    return {
        "path": str(path),
        "revision": str(revision_row[0]) if revision_row else None,
    }


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _prune_backups(directory: Path, retention: int) -> list[str]:
    backups = sorted(
        directory.glob("beast-*.db"),
        key=lambda path: path.stat().st_mtime,
        reverse=True,
    )
    removed: list[str] = []
    for stale in backups[retention:]:
        stale.unlink(missing_ok=True)
        stale.with_suffix(".db.json").unlink(missing_ok=True)
        removed.append(stale.name)
    return removed


def create_backup(
    *,
    source_path: Path | None = None,
    backup_dir: Path | None = None,
    retention: int | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    current = settings or get_settings()
    source = sqlite_database_path(current.database_url) if source_path is None else source_path
    directory = (
        _resolve_path(Path(current.backup_dir)) if backup_dir is None else backup_dir
    )
    keep = current.backup_retention_count if retention is None else retention
    if keep < 1:
        raise BEASTError("Retention count must be positive", code="BACKUP_RETENTION_INVALID")

    inspected = inspect_database(source)
    directory.mkdir(parents=True, exist_ok=True)
    stamp = f"{utcnow().strftime('%Y%m%dT%H%M%SZ')}-{uuid4().hex[:6]}"
    destination = directory / f"beast-{stamp}.db"

    with closing(sqlite3.connect(str(source))) as origin, closing(
        sqlite3.connect(str(destination))
    ) as target:
        origin.backup(target)

    destination_inspection = inspect_database(destination)
    checksum = _sha256(destination)
    metadata = {
        "created_at": utcnow().isoformat(),
        "revision": destination_inspection["revision"],
        "sha256": checksum,
        "size_bytes": destination.stat().st_size,
    }
    destination.with_suffix(".db.json").write_text(
        json.dumps(metadata, indent=2), encoding="utf-8"
    )
    removed = _prune_backups(directory, keep)
    return {
        "backup": str(destination),
        "revision": destination_inspection["revision"],
        "sha256": checksum,
        "removed": removed,
        "source_revision": inspected["revision"],
    }


def verify_backup(backup_path: Path) -> dict[str, Any]:
    inspected = inspect_database(backup_path)
    checksum = _sha256(backup_path)
    metadata_path = backup_path.with_suffix(".db.json")
    metadata_verified = False
    if metadata_path.is_file():
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise BEASTError(
                "Backup metadata is unreadable", code="BACKUP_METADATA_INVALID", status_code=400
            ) from exc
        if metadata.get("sha256") != checksum:
            raise BEASTError(
                "Backup checksum does not match its metadata",
                code="BACKUP_CHECKSUM_MISMATCH",
                status_code=400,
            )
        metadata_verified = True
    return {
        "backup": str(backup_path),
        "revision": inspected["revision"],
        "sha256": checksum,
        "metadata_verified": metadata_verified,
    }


def restore_backup(
    backup_path: Path,
    target_path: Path,
    *,
    confirmed: bool,
    safety_dir: Path | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    if not confirmed:
        raise BEASTError(
            "Restore requires explicit confirmation",
            code="RESTORE_CONFIRMATION_REQUIRED",
            status_code=400,
        )
    verified = verify_backup(backup_path)
    if not verified["metadata_verified"]:
        raise BEASTError(
            "Restore requires verified backup metadata",
            code="BACKUP_METADATA_MISSING",
            status_code=400,
        )

    current = settings or get_settings()
    if target_path.exists():
        create_backup(
            source_path=target_path,
            backup_dir=safety_dir or _resolve_path(Path(current.backup_dir)),
            retention=max(current.backup_retention_count, 2),
            settings=current,
        )

    temporary = target_path.with_name(f".{target_path.name}.restore-tmp")
    shutil.copyfile(backup_path, temporary)
    try:
        os.replace(temporary, target_path)
    finally:
        temporary.unlink(missing_ok=True)

    restored = inspect_database(target_path)
    return {
        "target": str(target_path),
        "revision": restored["revision"],
        "sha256": verified["sha256"],
    }


def latest_backup_age(
    directory: Path | None = None,
    *,
    settings: Settings | None = None,
) -> int | None:
    current = settings or get_settings()
    location = _resolve_path(Path(current.backup_dir)) if directory is None else directory
    if not location.is_dir():
        return None
    backups = [path for path in location.glob("beast-*.db") if path.is_file()]
    if not backups:
        return None
    newest = max(backups, key=lambda path: path.stat().st_mtime)
    modified = datetime.fromtimestamp(newest.stat().st_mtime, tz=UTC)
    return max(0, int((utcnow() - modified).total_seconds()))
