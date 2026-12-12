"""Shared pytest fixtures using an isolated temporary SQLite database.

All tests monkeypatch app.database, app.main, and ai_worker.worker so pytest
never connects to or mutates the configured MySQL or local SQLite database.
"""

from pathlib import Path
import sys
from typing import Generator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

import app.database as app_database
from app.database import Base, get_db
import app.main as app_main
import app.models  # noqa: F401
from app.main import app as fastapi_app
import ai_worker.worker as worker_mod
from app.models.user import User, UserRole
from app.utils.security import create_access_token, hash_password


@pytest.fixture()
def db_session(tmp_path: Path, monkeypatch) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_urban_threat.db"
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(test_engine, "connect")
    def _enable_fk(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Isolate global engine/session references from live MySQL or live SQLite DB
    monkeypatch.setattr(app_database, "engine", test_engine)
    monkeypatch.setattr(app_database, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(app_main, "init_db", lambda: Base.metadata.create_all(bind=test_engine))
    monkeypatch.setattr(worker_mod, "SessionLocal", TestingSessionLocal)
    monkeypatch.setattr(worker_mod, "init_db", lambda: Base.metadata.create_all(bind=test_engine))

    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()
        test_engine.dispose()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    fastapi_app.dependency_overrides[get_db] = _override_get_db
    with TestClient(fastapi_app) as test_client:
        yield test_client
    fastapi_app.dependency_overrides.clear()


@pytest.fixture()
def admin_user(db_session: Session) -> User:
    user = User(
        full_name="Test Admin",
        email="admin@test.local",
        hashed_password=hash_password("AdminPass123!"),
        role=UserRole.ADMIN.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def operator_user(db_session: Session) -> User:
    user = User(
        full_name="Test Operator",
        email="operator@test.local",
        hashed_password=hash_password("OperatorPass123!"),
        role=UserRole.OPERATOR.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def citizen_user(db_session: Session) -> User:
    user = User(
        full_name="Test Citizen",
        email="citizen@test.local",
        hashed_password=hash_password("CitizenPass123!"),
        role=UserRole.CITIZEN.value,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def admin_headers(admin_user: User) -> dict:
    token = create_access_token(subject=str(admin_user.id), role=admin_user.role)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def operator_headers(operator_user: User) -> dict:
    token = create_access_token(subject=str(operator_user.id), role=operator_user.role)
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def citizen_headers(citizen_user: User) -> dict:
    token = create_access_token(subject=str(citizen_user.id), role=citizen_user.role)
    return {"Authorization": f"Bearer {token}"}
