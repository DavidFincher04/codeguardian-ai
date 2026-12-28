"""Demo user seeding script (owner W2).

Run from ``backend/``::

    python -m scripts.seed_demo

Creates or updates the demo account from ``DEMO_USER_EMAIL`` and
``DEMO_USER_PASSWORD`` using the same Argon2id password hashing as the auth
API. The password is never printed. Missing or invalid configuration exits with
a non-zero status and a clear error message.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence

from sqlalchemy import select

from app.core.config import settings
from app.core.security import hash_password
from app.db import SessionLocal
from app.models import User
from app.services.auth_service import normalize_email, validate_email_shape

PASSWORD_MIN_LENGTH = 8
PASSWORD_MAX_LENGTH = 128


def main(argv: Sequence[str] | None = None) -> int:
    """Create or update the demo user. Returns a process exit code."""
    del argv
    email = (settings.demo_user_email or "").strip()
    password = settings.demo_user_password or ""

    if not email or not password:
        print(
            "seed_demo: DEMO_USER_EMAIL and DEMO_USER_PASSWORD must be set "
            "(for example in .env or the environment).",
            file=sys.stderr,
        )
        return 2
    if not (PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH):
        print(
            "seed_demo: DEMO_USER_PASSWORD must be between 8 and 128 characters.",
            file=sys.stderr,
        )
        return 2
    try:
        normalized = validate_email_shape(email)
    except Exception as exc:  # AppError from shared validation
        print(f"seed_demo: invalid DEMO_USER_EMAIL: {getattr(exc, 'message', exc)}", file=sys.stderr)
        return 2

    db = SessionLocal()
    try:
        user = db.execute(
            select(User).where(User.email == normalize_email(normalized))
        ).scalar_one_or_none()
        password_hash = hash_password(password)
        if user is None:
            user = User(email=normalized, password_hash=password_hash, display_name=None)
            db.add(user)
            action = "created"
        else:
            user.password_hash = password_hash
            action = "updated"
        db.commit()
        db.refresh(user)
        print(f"seed_demo: demo user {action}: {user.email} (id={user.id})")
        return 0
    except Exception as exc:
        db.rollback()
        print(f"seed_demo: database error: {type(exc).__name__}", file=sys.stderr)
        return 1
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
