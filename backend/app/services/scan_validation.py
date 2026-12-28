"""Scan validation stub (W0 placeholder; owner W3 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def validate_submission(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for multipart scan validation (owner W3)."""
    del args, kwargs
    raise NotImplementedError("scan_validation is not implemented in the W0 foundation")


__all__ = ["validate_submission"]
