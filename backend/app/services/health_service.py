"""Health service stub (W0 placeholder; owner W1 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def get_health(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for the health checks (owner W1)."""
    del args, kwargs
    raise NotImplementedError("health_service.get_health is not implemented in the W0 foundation")


__all__ = ["get_health"]
