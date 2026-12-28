"""Ownership service stub (W0 placeholder; owner W2 replaces it).

After W2 lands, ``get_owned_scan(db, scan_id, user) -> Scan`` is the single
ownership implementation; missing, malformed or foreign scans all raise
``404 NOT_FOUND``.
"""

from __future__ import annotations

from typing import Any, NoReturn


def get_owned_scan(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for the ownership lookup (owner W2)."""
    del args, kwargs
    raise NotImplementedError("ownership.get_owned_scan is not implemented in the W0 foundation")


__all__ = ["get_owned_scan"]
