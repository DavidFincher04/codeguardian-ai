"""Summary service stub (W0 placeholder; owner W3 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def build_summary(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for ScanSummary computation and terminal status rules (owner W3)."""
    del args, kwargs
    raise NotImplementedError("summary_service is not implemented in the W0 foundation")


__all__ = ["build_summary"]
