import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.auth.service import create_user
from app.core.clock import utcnow
from app.core.config import Settings
from app.core.errors import BEASTError
from app.database.models import Device, User
from app.recovery.service import create_backup, restore_backup, verify_backup


def make_database(path: Path, marker: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(str(path))) as connection:
        connection.execute("CREATE TABLE users (id TEXT PRIMARY KEY, username TEXT)")
        connection.execute("CREATE TABLE alembic_version (version_num TEXT)")
        connection.execute("INSERT INTO users VALUES (?, ?)", ("owner", marker))
        connection.execute("INSERT INTO alembic_version VALUES (?)", ("0005",))
        connection.commit()


def read_marker(path: Path) -> str:
    with closing(sqlite3.connect(str(path))) as connection:
        row = connection.execute("SELECT username FROM users WHERE id = 'owner'").fetchone()
    assert row is not None
    return str(row[0])


def settings(tmp_path: Path) -> Settings:
    return Settings(backup_dir=str(tmp_path / "backups"), backup_retention_count=2)


def test_create_backup_verifies_checksum_and_prunes_old_copies(tmp_path: Path) -> None:
    source = tmp_path / "beast.db"
    make_database(source, "live")
    current = settings(tmp_path)

    result = create_backup(source_path=source, settings=current)
    backup = Path(str(result["backup"]))
    verified = verify_backup(backup)

    assert result["revision"] == "0005"
    assert result["sha256"] == verified["sha256"]
    assert verified["metadata_verified"] is True
    assert backup.with_suffix(".db.json").is_file()
    assert read_marker(backup) == "live"

    for _ in range(2):
        result = create_backup(source_path=source, settings=current)
    assert len(list((tmp_path / "backups").glob("beast-*.db"))) == 2
    backup = Path(str(result["backup"]))

    metadata_path = backup.with_suffix(".db.json")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    metadata["sha256"] = "0" * 64
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")
    with pytest.raises(BEASTError, match="checksum"):
        verify_backup(backup)


def test_restore_requires_confirmation_and_safety_backup(tmp_path: Path) -> None:
    source = tmp_path / "beast.db"
    make_database(source, "live")
    seed = tmp_path / "seed.db"
    make_database(seed, "restored")
    current = settings(tmp_path)
    seeded = create_backup(
        source_path=seed,
        backup_dir=tmp_path / "verified",
        settings=current,
    )
    backup = Path(str(seeded["backup"]))

    with pytest.raises(BEASTError, match="confirmation"):
        restore_backup(backup, source, confirmed=False, settings=current)
    assert read_marker(source) == "live"

    result = restore_backup(backup, source, confirmed=True, settings=current)
    assert read_marker(source) == "restored"
    assert result["revision"] == "0005"
    assert len(list((tmp_path / "backups").glob("beast-*.db"))) == 1
    safety = next((tmp_path / "backups").glob("beast-*.db"))
    assert read_marker(safety) == "live"


def test_restore_rejects_backup_without_verified_metadata(tmp_path: Path) -> None:
    source = tmp_path / "beast.db"
    make_database(source, "live")
    backup = tmp_path / "unverified.db"
    make_database(backup, "restored")

    with pytest.raises(BEASTError, match="metadata"):
        restore_backup(backup, source, confirmed=True, settings=settings(tmp_path))
    assert read_marker(source) == "live"


@pytest.fixture()
def auth_headers(client: TestClient, owner: None) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": "owner", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_diagnostics_requires_owner_session(client: TestClient) -> None:
    assert client.get("/api/v1/system/diagnostics").status_code == 401


def test_diagnostics_counts_only_owner_devices(
    client: TestClient,
    auth_headers: dict[str, str],
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.system.diagnostics.latest_backup_age", lambda: 10)
    with session_factory() as db:
        owner = db.query(User).filter(User.username == "owner").one()
        other = create_user(db, "other", "correct-horse-battery-staple")
        db.add_all(
            [
                Device(
                    owner_id=owner.id,
                    name="Acer",
                    os="Windows",
                    status="ENROLLED",
                    last_seen_at=utcnow(),
                ),
                Device(owner_id=other.id, name="Someone else", os="Windows"),
            ]
        )
        db.commit()

    response = client.get("/api/v1/system/diagnostics", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["devices"] == {
        "total": 1,
        "online": 1,
        "by_status": {"ENROLLED": 1},
    }
    assert body["backup"]["age_seconds"] == 10
    assert "No recent verified database backup was found" not in body["warnings"]
    assert "No enrolled device has checked in recently" not in body["warnings"]
    assert "memory_percent" in body["server"]
    assert body["notifications"]["worker_enabled"] is True
    assert body["workflows"]["total"] == 0
    assert body["workflows"]["worker_enabled"] is True
