"""Report service stub (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def build_report(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for JSON/HTML report generation (owner W7)."""
    del args, kwargs
    raise NotImplementedError("report_service is not implemented in the W0 foundation")


__all__ = ["build_report"]
