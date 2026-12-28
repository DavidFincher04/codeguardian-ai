"""Scan service stub (W0 placeholder; owner W3 replaces it)."""

from __future__ import annotations

from typing import Any, NoReturn


def create_scan(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for scan submission (owner W3)."""
    del args, kwargs
    raise NotImplementedError("scan_service.create_scan is not implemented in the W0 foundation")


def list_scans(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for scan listing (owner W3)."""
    del args, kwargs
    raise NotImplementedError("scan_service.list_scans is not implemented in the W0 foundation")


def delete_scan(*args: Any, **kwargs: Any) -> NoReturn:
    """Placeholder for scan deletion (owner W3)."""
    del args, kwargs
    raise NotImplementedError("scan_service.delete_scan is not implemented in the W0 foundation")


__all__ = ["create_scan", "delete_scan", "list_scans"]
