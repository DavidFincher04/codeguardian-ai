"""Auth service: registration, credential checks and Argon2id rehash (owner W2)."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import (
    hash_password,
    needs_rehash,
    verify_password,
    verify_password_constant_time,
)
from app.models import User

# Deliberately simple email shape check; the schema enforces length 3-320.
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

INVALID_CREDENTIALS_MESSAGE = "Invalid email or password"


def normalize_email(email: str) -> str:
    """Trim surrounding whitespace and lower-case an email address."""
    return email.strip().lower()


def _validation_details(field: str, message: str, error_type: str) -> dict[str, Any]:
    return {
        "errors": [
            {
                "loc": ["body", field],
                "field": field,
                "message": message,
                "type": error_type,
            }
        ]
    }


def validate_email_shape(email: str) -> str:
    """Return the normalized email or raise ``422 VALIDATION_ERROR``."""
    normalized = normalize_email(email)
    if (
        not normalized
        or len(normalized) > 320
        or normalized.count("@") != 1
        or not _EMAIL_RE.match(normalized)
    ):
        raise AppError(
            "VALIDATION_ERROR",
            "Invalid email address",
            422,
            _validation_details("email", "Invalid email address", "value_error.email"),
        )
    local, domain = normalized.rsplit("@", 1)
    if len(local) > 64 or ".." in local or ".." in domain or domain.startswith(".") or domain.endswith("."):
        raise AppError(
            "VALIDATION_ERROR",
            "Invalid email address",
            422,
            _validation_details("email", "Invalid email address", "value_error.email"),
        )
    return normalized


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.execute(select(User).where(User.email == email)).scalar_one_or_none()


def register_user(
    db: Session,
    email: str,
    password: str,
    display_name: str | None = None,
) -> User:
    """Create a new user with an Argon2id password hash."""
    normalized = validate_email_shape(email)
    if get_user_by_email(db, normalized) is not None:
        raise AppError(
            "EMAIL_TAKEN",
            "An account with this email already exists",
            409,
            {"field": "email"},
        )

    clean_display_name = display_name.strip() if isinstance(display_name, str) else None
    if clean_display_name == "":
        clean_display_name = None

    user = User(
        email=normalized,
        password_hash=hash_password(password),
        display_name=clean_display_name,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(
            "EMAIL_TAKEN",
            "An account with this email already exists",
            409,
            {"field": "email"},
        ) from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """Verify credentials or raise generic ``401 INVALID_CREDENTIALS``.

    Unknown emails still perform an Argon2 verify against a dummy hash to keep
    timing uniform. A valid login transparently upgrades legacy hashes.
    """
    normalized = normalize_email(email)
    user = get_user_by_email(db, normalized)
    password_hash = user.password_hash if user is not None else None
    ok = verify_password_constant_time(password, password_hash)
    if user is None or not ok:
        raise AppError(
            "INVALID_CREDENTIALS",
            INVALID_CREDENTIALS_MESSAGE,
            401,
        )
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)
        db.commit()
        db.refresh(user)
    return user


__all__ = [
    "INVALID_CREDENTIALS_MESSAGE",
    "authenticate_user",
    "get_user_by_email",
    "normalize_email",
    "register_user",
    "validate_email_shape",
]
