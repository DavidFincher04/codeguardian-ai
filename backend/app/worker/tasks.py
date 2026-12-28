"""Scan pipeline task stub (W0 placeholder; owner W3 replaces it)."""

from __future__ import annotations

from typing import NoReturn


def process_scan(scan_id: str) -> NoReturn:
    """Placeholder for the scan pipeline (owner W3)."""
    del scan_id
    raise NotImplementedError("worker.tasks.process_scan is not implemented in the W0 foundation")


__all__ = ["process_scan"]
