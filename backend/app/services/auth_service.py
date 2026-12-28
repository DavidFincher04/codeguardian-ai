"""Auth service stub (W0 placeholder; owner W2 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def _not_implemented() -> NoReturn:
    raise NotImplementedError("auth_service is not implemented in the W0 foundation")


def register_user(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for user registration (owner W2)."""
    del args, kwargs
    _not_implemented()


def authenticate_user(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for credential verification (owner W2)."""
    del args, kwargs
    _not_implemented()


__all__ = ["register_user", "authenticate_user"]
