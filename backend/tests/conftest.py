"""Shared pytest fixtures for every backend workstream (owner W2).

Database selection
------------------
The test database URL is read from ``TEST_DATABASE_URL`` (preferred) or
``DATABASE_URL`` from the process environment. It must be a PostgreSQL URL
whose database name contains ``test`` (for example ``codeguardian_test``);
otherwise fixtures refuse to run to protect development/production data.
``TEST_DATABASE_URL`` is read from the process environment (it is optional and
not part of ``.env.example``; ``Settings`` also exposes it as an unused
test-only field) and is documented in ``docs/handoffs/W2.md``.

Schema strategy
---------------
The schema is created once per pytest session from the real SQLAlchemy models
(``Base.metadata.create_all`` after explicitly creating the seven native
PostgreSQL enum types, which W0 declared with ``create_type=False``), and all
tables are truncated before every DB-using test. Tests therefore do not depend
on execution order. ``DATABASE_URL`` is set from the test URL before importing
``app`` modules so the application's engine points at the test database.
"""

from __future__ import annotations

import os
import uuid
from collections.abc import Callable, Generator, Iterator
from datetime import datetime

import pytest

# Must run before importing any app modules: app.core.config / app.db bind
# settings and the engine at import time.
_TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
if _TEST_DATABASE_URL:
    os.environ["DATABASE_URL"] = _TEST_DATABASE_URL
# Force deterministic test settings even if the developer shell exports
# production values (tests that need production behaviour build Settings
# explicitly or monkeypatch the singleton).
os.environ["ENV"] = "test"
os.environ["COOKIE_SECURE"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "true"
os.environ["JWT_SECRET"] = "test-jwt-secret-do-not-use-in-production"

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import models  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import (  # noqa: E402
    Base,
    Scan,
    ScanStatus,
    SourceKind,
    User,
)

DEFAULT_TEST_PASSWORD = "Test-Passw0rd!"

_ENUM_TYPES = (
    models.SEVERITY_ENUM,
    models.CONFIDENCE_ENUM,
    models.SCAN_STATUS_ENUM,
    models.SOURCE_KIND_ENUM,
    models.FINDING_SOURCE_ENUM,
    models.FUNCTION_STATUS_ENUM,
    models.RISK_BAND_ENUM,
)

_TRUNCATE_SQL = (
    "TRUNCATE TABLE function_analyses, findings, scan_files, scans, users "
    "RESTART IDENTITY CASCADE"
)


def _validated_database_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not url:
        raise RuntimeError(
            "Test database is not configured. Set TEST_DATABASE_URL (preferred) "
            "or DATABASE_URL to a PostgreSQL database whose name contains 'test', "
            "for example postgresql+psycopg://codeguardian:codeguardian@"
            "localhost:5432/codeguardian_test."
        )
    parsed = make_url(url)
    if not parsed.drivername.startswith("postgresql"):
        raise RuntimeError(
            f"Tests require PostgreSQL, got driver {parsed.drivername!r}."
        )
    database = parsed.database or ""
    if "test" not in database.lower():
        raise RuntimeError(
            f"Refusing to run tests against non-test database {database!r}: "
            "the database name must contain 'test'."
        )
    return url


@pytest.fixture(autouse=True)
def _reset_rate_limiter() -> Iterator[None]:
    """Every test starts and ends with an empty in-memory rate limiter."""
    reset_rate_limits()
    yield
    reset_rate_limits()


@pytest.fixture(scope="session")
def _schema() -> Iterator[None]:
    """Create enum types + tables once per session; dispose engine at end."""
    _validated_database_url()
    with engine.begin() as connection:
        for enum_type in _ENUM_TYPES:
            enum_type.create(connection, checkfirst=True)
    Base.metadata.create_all(bind=engine)
    yield
    engine.dispose()


@pytest.fixture
def _reset_db(_schema: None) -> Iterator[None]:
    """Truncate every table before each DB-using test (order independence)."""
    with engine.begin() as connection:
        connection.execute(text(_TRUNCATE_SQL))
    yield


@pytest.fixture
def app() -> FastAPI:
    """A fresh FastAPI application from ``create_app()``."""
    return create_app()


@pytest.fixture
def client(app: FastAPI, _reset_db: None) -> Iterator[TestClient]:
    """Unauthenticated TestClient against a clean database.

    The lifespan runs inside the context manager. Requesting this fixture
    truncates all tables first so tests using only ``client`` remain
    order-independent.
    """
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db(_reset_db: None) -> Iterator[Session]:
    """Request/test-scoped SQLAlchemy session against the test database."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def user_factory(db: Session) -> Callable[..., User]:
    """Return ``make_user(email=None, password=..., display_name=None) -> User``."""

    def make_user(
        email: str | None = None,
        password: str = DEFAULT_TEST_PASSWORD,
        display_name: str | None = None,
    ) -> User:
        resolved_email = (
            email if email is not None else f"user-{uuid.uuid4().hex[:12]}@example.com"
        )
        user = User(
            email=resolved_email.strip().lower(),
            password_hash=hash_password(password),
            display_name=display_name,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    return make_user


@pytest.fixture
def auth_user(user_factory: Callable[..., User]) -> User:
    """Fresh user A used by ``auth_client``."""
    return user_factory(email="alice@example.com", display_name="Alice")


@pytest.fixture
def other_user(user_factory: Callable[..., User]) -> User:
    """Fresh user B used by ``other_auth_client``."""
    return user_factory(email="bob@example.com", display_name="Bob")


@pytest.fixture
def auth_client(app: FastAPI, auth_user: User) -> Iterator[TestClient]:
    """TestClient logged in as fresh user A (``alice@example.com``)."""
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/v1/auth/login",
            json={"email": auth_user.email, "password": DEFAULT_TEST_PASSWORD},
        )
        assert response.status_code == 200, response.text
        test_client.user = auth_user  # type: ignore[attr-defined]
        yield test_client


@pytest.fixture
def other_auth_client(app: FastAPI, other_user: User) -> Iterator[TestClient]:
    """TestClient logged in as fresh user B (``bob@example.com``)."""
    with TestClient(app) as test_client:
        response = test_client.post(
            "/api/v1/auth/login",
            json={"email": other_user.email, "password": DEFAULT_TEST_PASSWORD},
        )
        assert response.status_code == 200, response.text
        test_client.user = other_user  # type: ignore[attr-defined]
        yield test_client


@pytest.fixture
def make_scan(db: Session) -> Callable[..., Scan]:
    """Return a factory creating persisted scans for ownership/API tests."""

    def _make_scan(
        user: User,
        *,
        scan_id: str | uuid.UUID | None = None,
        status: ScanStatus | str = ScanStatus.completed,
        stage: str | None = None,
        progress: int = 0,
        source_kind: SourceKind | str = SourceKind.paste,
        engine_version: str | None = None,
        model_version: str | None = None,
        summary: dict | None = None,
        error_message: str | None = None,
        created_at: datetime | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
    ) -> Scan:
        resolved_status = ScanStatus(status) if isinstance(status, str) else status
        resolved_source = (
            SourceKind(source_kind) if isinstance(source_kind, str) else source_kind
        )
        resolved_id: uuid.UUID | None
        if isinstance(scan_id, str):
            resolved_id = uuid.UUID(scan_id)
        else:
            resolved_id = scan_id
        scan_kwargs: dict[str, object] = {
            "id": resolved_id or uuid.uuid4(),
            "user_id": user.id,
            "status": resolved_status,
            "stage": stage,
            "progress": progress,
            "source_kind": resolved_source,
            "engine_version": engine_version or settings.engine_version,
            "model_version": model_version,
            "summary": dict(summary) if summary is not None else {},
            "error_message": error_message,
            "started_at": started_at,
            "completed_at": completed_at,
        }
        if created_at is not None:
            scan_kwargs["created_at"] = created_at
        scan = Scan(**scan_kwargs)
        db.add(scan)
        db.commit()
        db.refresh(scan)
        return scan

    return _make_scan


__all__ = ["DEFAULT_TEST_PASSWORD"]
