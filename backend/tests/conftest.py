"""Pytest fixtures providing an isolated SQLite database and auth helpers per test."""

from collections.abc import Generator
from pathlib import Path
import sys
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.auth import models as auth_models  # noqa: F401, E402
from app.auth.dependencies import get_current_user, verify_csrf  # noqa: E402
from app.auth.models import User  # noqa: E402
from app.auth.security import hash_password, rate_limiter, utc_now_iso  # noqa: E402
from app.database import models  # noqa: F401, E402
from app.database.db import Base, get_db  # noqa: E402
from app.main import create_app, seed_database_if_empty  # noqa: E402


@pytest.fixture()
def db_session(tmp_path: Path) -> Generator[Session, None, None]:
    rate_limiter.reset()
    db_file = tmp_path / "test_sme_cashflow.db"
    test_engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )

    Base.metadata.create_all(bind=test_engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        rate_limiter.reset()


@pytest.fixture()
def anon_client(db_session: Session) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def test_owner(db_session: Session) -> User:
    user = User(
        email="owner@testbusiness.in",
        full_name="Test Owner",
        business_name="Test SME Pvt Ltd",
        role="owner",
        hashed_password=hash_password("StrongPass#2026"),
        failed_attempts=0,
        locked_until=None,
        created_at=utc_now_iso(),
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture()
def client(db_session: Session, test_owner: User) -> Generator[TestClient, None, None]:
    app = create_app()

    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    def override_current_user() -> User:
        return test_owner

    def override_csrf() -> None:
        return None

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_current_user
    app.dependency_overrides[verify_csrf] = override_csrf
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client
    app.dependency_overrides.clear()


@pytest.fixture()
def seeded_client(client: TestClient, db_session: Session, test_owner: User) -> TestClient:
    seed_database_if_empty(db_session, owner_id=test_owner.id)
    return client
