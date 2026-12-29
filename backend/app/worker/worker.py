"""In-process scan worker and queue facade (owner W3).

Contract: ``docs/workstreams.md`` A2.3 and the W3 section.

The queue is an in-process ``queue.Queue[str]`` drained by a single daemon
thread, one scan at a time. It is deliberately not persisted: scans still
``queued``/``running`` at process start are terminalized by
``mark_stale_scans_failed`` when the application lifespan starts.
"""

from __future__ import annotations

import logging
import queue
import threading
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.models import Scan as ScanRow
from app.models import ScanStatus
from app.services.summary_service import (
    make_diagnostic,
    normalize_diagnostics,
    normalize_summary,
)

logger = logging.getLogger("app.worker")

#: Module-level FIFO queue of scan ids as strings.
scan_queue: queue.Queue[str] = queue.Queue()

_THREAD_NAME = "codeguardian-scan-worker"
_POLL_INTERVAL_SECONDS = 0.1
_STOP_JOIN_TIMEOUT_SECONDS = 5.0

STALE_ERROR_MESSAGE = "Server restarted before the scan finished - resubmit."

_lock = threading.Lock()
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None
_active_scan_id: str | None = None


def _execute_scan(scan_id: str) -> None:
    """Run one queued scan, isolating any unexpected failure."""
    global _active_scan_id
    with _lock:
        _active_scan_id = scan_id
    try:
        # Imported lazily so a broken pipeline import never blocks the API.
        from app.worker import tasks

        tasks.process_scan(scan_id)
    except Exception:  # noqa: BLE001 - the worker thread must survive any job
        logger.exception("worker_job_failed scan_id=%s", scan_id)
    finally:
        with _lock:
            if _active_scan_id == scan_id:
                _active_scan_id = None


def _worker_loop() -> None:
    while not _stop_event.is_set():
        try:
            scan_id = scan_queue.get(timeout=_POLL_INTERVAL_SECONDS)
        except queue.Empty:
            continue
        try:
            _execute_scan(scan_id)
        finally:
            scan_queue.task_done()


def start_worker() -> None:
    """Start the single background worker thread (idempotent)."""
    global _worker_thread
    with _lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return
        _stop_event.clear()
        thread = threading.Thread(
            target=_worker_loop,
            name=_THREAD_NAME,
            daemon=True,
        )
        _worker_thread = thread
        thread.start()


def stop_worker() -> None:
    """Signal the worker thread to stop and wait briefly for it (idempotent)."""
    global _worker_thread
    with _lock:
        thread = _worker_thread
        _stop_event.set()
    if thread is not None and thread.is_alive():
        thread.join(timeout=_STOP_JOIN_TIMEOUT_SECONDS)
    with _lock:
        if _worker_thread is not None and not _worker_thread.is_alive():
            _worker_thread = None


def enqueue_scan(scan_id: str) -> None:
    """Add a scan id to the in-process FIFO queue."""
    scan_queue.put(str(scan_id))


def worker_status() -> dict[str, Any]:
    """Return ``{running, queue_depth, active_scan_id}`` for health checks."""
    with _lock:
        thread = _worker_thread
        running = thread is not None and thread.is_alive()
        active = _active_scan_id if running else None
    return {
        "running": running,
        "queue_depth": scan_queue.qsize(),
        "active_scan_id": active,
    }


def _stale_diagnostic() -> dict[str, Any]:
    return make_diagnostic(
        "SERVER_RESTARTED",
        STALE_ERROR_MESSAGE,
        severity="error",
        stage="failed",
    )


def mark_stale_scans_failed(db: Session | None = None) -> int:
    """Terminalize scans left ``queued``/``running`` by a previous process."""
    owns_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        rows = (
            session.execute(
                select(ScanRow).where(
                    ScanRow.status.in_((ScanStatus.queued, ScanStatus.running))
                )
            )
            .scalars()
            .all()
        )
        now = datetime.now(timezone.utc)
        diagnostic = _stale_diagnostic()
        for row in rows:
            summary = normalize_summary(row.summary)
            summary["diagnostics"] = normalize_diagnostics(
                [*summary.get("diagnostics", []), diagnostic]
            )
            row.status = ScanStatus.failed
            row.stage = "failed"
            row.progress = 100
            row.completed_at = now
            row.error_message = STALE_ERROR_MESSAGE
            row.summary = summary
        if rows:
            session.commit()
        return len(rows)
    except Exception:
        if session is not None:
            session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


__all__ = [
    "STALE_ERROR_MESSAGE",
    "enqueue_scan",
    "mark_stale_scans_failed",
    "scan_queue",
    "start_worker",
    "stop_worker",
    "worker_status",
]
