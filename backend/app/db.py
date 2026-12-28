"""Database engine, session factory and FastAPI dependency (owner W2).

Importing this module creates the SQLAlchemy engine lazily (no connection is
opened until a session is used), so tests and placeholders can import ``app.main``
without a running PostgreSQL server.
"""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import settings
from app.models import Base

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,
    future=True,
)
SessionLocal = sessionmaker(
    bind=engine,
    autocommit=False,
    autoflush=False,
    expire_on_commit=False,
)
# Explicit alias used by callers that prefer the factory name.
SessionFactory = SessionLocal


def get_db() -> Generator[Session, None, None]:
    """Yield a request-scoped SQLAlchemy session; commit/rollback/close safely."""
    db = SessionLocal()
    try:
        yield db
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


__all__ = ["Base", "SessionFactory", "SessionLocal", "engine", "get_db"]
