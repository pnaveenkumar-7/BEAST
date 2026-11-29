from collections.abc import Generator, Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.auth.service import create_user
from app.core.rate_limit import reset_all_rate_limits
from app.database.base import Base
from app.database.session import get_db
from app.main import app


@pytest.fixture(autouse=True)
def no_background_workers(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("app.main.start_worker", lambda: None)
    monkeypatch.setattr("app.main.start_workflow_worker", lambda: None)


@pytest.fixture()
def engine() -> Iterator[Engine]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_foreign_keys(dbapi_connection: object, _: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@pytest.fixture()
def owner(session_factory: sessionmaker[Session]) -> None:
    with session_factory() as db:
        create_user(db, "owner", "correct-horse-battery-staple")


@pytest.fixture()
def client(
    engine: Engine, session_factory: sessionmaker[Session]
) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        with session_factory() as db:
            yield db

    app.dependency_overrides[get_db] = override_get_db
    reset_all_rate_limits()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    reset_all_rate_limits()
