"""Analytics service stub (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def get_analytics_summary(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for the per-user analytics summary (owner W7)."""
    del args, kwargs
    raise NotImplementedError("analytics_service is not implemented in the W0 foundation")


__all__ = ["get_analytics_summary"]
