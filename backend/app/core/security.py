"""Password hashing, JWT session tokens and cookie helpers (owner W2).

Passwords use Argon2id (``argon2-cffi`` default ``PasswordHasher``).
Session tokens are HS256 JWTs with claims ``sub`` (user UUID string), ``iat``
and ``exp``; the token lives only in the ``cg_session`` HttpOnly cookie.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from argon2.low_level import Type
from fastapi import Response

from app.core.config import settings

SESSION_COOKIE_NAME = "cg_session"
JWT_ALGORITHM = "HS256"

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'"
)

# The printable HTML report is loaded into a hidden same-origin iframe by the
# "Print / Save as PDF" action, so that one successful response allows
# same-origin framing only. Every other response keeps `frame-ancestors 'none'`.
REPORT_HTML_CONTENT_SECURITY_POLICY = CONTENT_SECURITY_POLICY.replace(
    "frame-ancestors 'none'", "frame-ancestors 'self'"
)

# Security headers added to every response (API, errors and SPA HTML/assets).
SECURITY_HEADERS: dict[str, str] = {
    "Content-Security-Policy": CONTENT_SECURITY_POLICY,
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
}


def apply_security_headers(
    headers: Any, *, allow_same_origin_framing: bool = False
) -> None:
    """Set the frozen security headers on a mutable header collection.

    ``allow_same_origin_framing`` is only for the successful printable HTML
    report response so the SPA can print it from a same-origin iframe.
    """
    for name, value in SECURITY_HEADERS.items():
        if allow_same_origin_framing and name == "Content-Security-Policy":
            value = REPORT_HTML_CONTENT_SECURITY_POLICY
        elif allow_same_origin_framing and name == "X-Frame-Options":
            value = "SAMEORIGIN"
        headers[name] = value

# Explicit Argon2id parameters (argon2-cffi defaults, pinned for clarity).
_hasher = PasswordHasher(type=Type.ID)


class TokenError(Exception):
    """Raised when a session token is missing claims, malformed or expired."""


def hash_password(password: str) -> str:
    """Return an Argon2id hash for ``password``."""
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify ``password`` against ``password_hash`` without raising."""
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    """Return True when ``password_hash`` should be upgraded on next login."""
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False


@lru_cache(maxsize=1)
def dummy_password_hash() -> str:
    """A valid Argon2id hash used to equalize timing for unknown emails."""
    return hash_password("codeguardian-dummy-password")


def verify_password_constant_time(password: str, password_hash: str | None) -> bool:
    """Verify against ``password_hash``; always hash/verify when unknown."""
    if password_hash is None:
        verify_password(password, dummy_password_hash())
        return False
    return verify_password(password, password_hash)


def create_session_token(
    user_id: str | uuid.UUID,
    *,
    now: datetime | None = None,
    ttl_hours: int | None = None,
    secret: str | None = None,
) -> str:
    """Create an HS256 JWT for ``user_id`` with ``sub``, ``iat`` and ``exp``."""
    issued_at = now or datetime.now(timezone.utc)
    if issued_at.tzinfo is None:
        issued_at = issued_at.replace(tzinfo=timezone.utc)
    ttl = settings.session_ttl_hours if ttl_hours is None else ttl_hours
    expires_at = issued_at + timedelta(hours=ttl)
    payload: dict[str, Any] = {
        "sub": str(user_id),
        "iat": int(issued_at.timestamp()),
        "exp": int(expires_at.timestamp()),
    }
    signing_secret = settings.jwt_secret if secret is None else secret
    return jwt.encode(payload, signing_secret, algorithm=JWT_ALGORITHM)


def decode_session_token(token: str, *, secret: str | None = None) -> str:
    """Decode a session JWT and return its ``sub`` (user UUID string).

    Raises ``TokenError`` for any malformed, expired or invalid token.
    """
    signing_secret = settings.jwt_secret if secret is None else secret
    try:
        payload = jwt.decode(
            token,
            signing_secret,
            algorithms=[JWT_ALGORITHM],
            options={"require": ["sub", "iat", "exp"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError("Invalid or expired session token") from exc
    sub = payload.get("sub")
    if not isinstance(sub, str) or not sub:
        raise TokenError("Invalid session token subject")
    try:
        uuid.UUID(sub)
    except ValueError as exc:
        raise TokenError("Invalid session token subject") from exc
    return sub


def set_session_cookie(response: Response, token: str) -> None:
    """Set the ``cg_session`` cookie with the frozen attributes."""
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=token,
        max_age=settings.session_ttl_hours * 3600,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


def clear_session_cookie(response: Response) -> None:
    """Delete the ``cg_session`` cookie using the same path and flags."""
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        secure=settings.cookie_secure,
        httponly=True,
        samesite="lax",
    )


__all__ = [
    "CONTENT_SECURITY_POLICY",
    "REPORT_HTML_CONTENT_SECURITY_POLICY",
    "JWT_ALGORITHM",
    "SECURITY_HEADERS",
    "SESSION_COOKIE_NAME",
    "TokenError",
    "apply_security_headers",
    "clear_session_cookie",
    "create_session_token",
    "decode_session_token",
    "dummy_password_hash",
    "hash_password",
    "needs_rehash",
    "set_session_cookie",
    "verify_password",
    "verify_password_constant_time",
]
