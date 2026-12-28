"""In-process scan worker facade (W0 placeholder; owner W3 replaces it).

All functions are safe no-ops so W1's health endpoint and W2's app startup work
before the real worker exists. Contract: docs/workstreams.md §2.3 and W3.
"""

from __future__ import annotations

from typing import Any


def start_worker() -> None:
    """Start the background worker thread (placeholder: no-op)."""
    return None


def stop_worker() -> None:
    """Stop the background worker thread (placeholder: no-op)."""
    return None


def enqueue_scan(scan_id: str) -> None:
    """Enqueue a scan for processing (placeholder: no-op)."""
    del scan_id
    return None


def worker_status() -> dict[str, Any]:
    """Report worker queue state (placeholder: always idle)."""
    return {"running": False, "queue_depth": 0, "active_scan_id": None}


def mark_stale_scans_failed() -> int:
    """Mark scans left running by a previous process as failed (placeholder: no-op)."""
    return 0


__all__ = [
    "enqueue_scan",
    "mark_stale_scans_failed",
    "start_worker",
    "stop_worker",
    "worker_status",
]
