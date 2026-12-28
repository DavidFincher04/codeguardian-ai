"""Request-id context and safe logging helpers (owner W2).

Log messages include the request id and never include passwords, cookies,
Authorization headers, tokens, full source code or secrets.
"""

from __future__ import annotations

import logging
from contextvars import ContextVar, Token

from app.core.config import settings

_request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

_configured_level: int | None = None


def configure_logging(level: str | None = None) -> None:
    """Configure the ``app`` logger level (idempotent, no secret output)."""
    global _configured_level
    level_name = (level or settings.log_level or "INFO").upper()
    level_value = getattr(logging, level_name, logging.INFO)
    logging.getLogger("app").setLevel(level_value)
    if _configured_level is None:
        root = logging.getLogger()
        if not root.handlers:
            logging.basicConfig(
                level=level_value,
                format="%(asctime)s %(levelname)s %(name)s %(message)s",
            )
        _configured_level = level_value


def new_request_id() -> str:
    """Generate a fresh request id."""
    import uuid

    return uuid.uuid4().hex


def get_request_id() -> str:
    return _request_id_var.get()


def set_request_id(request_id: str) -> Token[str]:
    return _request_id_var.set(request_id)


def reset_request_id(token: Token[str]) -> None:
    _request_id_var.reset(token)


__all__ = [
    "configure_logging",
    "get_request_id",
    "new_request_id",
    "reset_request_id",
    "set_request_id",
]
