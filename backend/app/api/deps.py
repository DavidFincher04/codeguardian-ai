"""Shared API dependencies (W0 placeholder; owner W2 replaces it).

After W2 lands, ``get_current_user`` resolves the ``cg_session`` cookie to an
existing user (else ``401 UNAUTHENTICATED``) and ``get_owned_scan`` delegates to
``app.services.ownership.get_owned_scan``.
"""

from __future__ import annotations

from typing import Any

from fastapi import HTTPException

_PLACEHOLDER_DETAIL = {
    "code": "NOT_IMPLEMENTED",
    "message": "Not implemented yet",
    "details": None,
}


def _not_implemented() -> HTTPException:
    return HTTPException(status_code=501, detail=dict(_PLACEHOLDER_DETAIL))


def get_current_user() -> Any:
    """Placeholder dependency: authentication is implemented by W2."""
    raise _not_implemented()


def get_owned_scan() -> Any:
    """Placeholder dependency: ownership checks are implemented by W2."""
    raise _not_implemented()


__all__ = ["get_current_user", "get_owned_scan"]
