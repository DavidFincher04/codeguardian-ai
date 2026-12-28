"""Shared API dependencies (owner W2).

``get_current_user`` resolves the ``cg_session`` cookie to an existing user
(else ``401 UNAUTHENTICATED``); ``get_owned_scan`` delegates to the single
ownership implementation in ``app.services.ownership``.
"""

from __future__ import annotations

import uuid

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.security import SESSION_COOKIE_NAME, TokenError, decode_session_token
from app.db import get_db
from app.models import Scan, User
from app.services.ownership import get_owned_scan as _get_owned_scan

__all__ = [
    "get_client_ip",
    "get_current_user",
    "get_current_user_optional",
    "get_db",
    "get_owned_scan",
]


def get_client_ip(request: Request) -> str:
    """Return the socket peer IP used for rate limiting.

    ``X-Forwarded-For`` is intentionally NOT trusted here because it is
    client-spoofable unless a trusted proxy is configured. Deployments behind
    a reverse proxy should apply proxy-level rate limiting or add a trusted
    proxy setting (see docs/handoffs/W2.md).
    """
    client = request.client
    if client is not None and client.host:
        return client.host
    return "unknown"


def _user_from_cookie(request: Request, db: Session) -> User | None:
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    try:
        subject = decode_session_token(token)
        user_id = uuid.UUID(subject)
    except (TokenError, ValueError):
        return None
    return db.get(User, user_id)


def get_current_user(
    request: Request,
    db: Session = Depends(get_db),
) -> User:
    """Resolve the session cookie to an existing user or raise 401."""
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        raise AppError("UNAUTHENTICATED", "Authentication required", 401)
    try:
        subject = decode_session_token(token)
        user_id = uuid.UUID(subject)
    except (TokenError, ValueError) as exc:
        raise AppError("UNAUTHENTICATED", "Invalid or expired session", 401) from exc
    user = db.get(User, user_id)
    if user is None:
        raise AppError("UNAUTHENTICATED", "Invalid or expired session", 401)
    return user


def get_current_user_optional(
    request: Request,
    db: Session = Depends(get_db),
) -> User | None:
    """Return the current user or ``None`` when unauthenticated/invalid."""
    return _user_from_cookie(request, db)


def get_owned_scan(
    scan_id: str,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Scan:
    """Resolve a scan owned by the current user (else 404 NOT_FOUND)."""
    return _get_owned_scan(db, scan_id, user)
