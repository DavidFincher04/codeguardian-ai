"""Worker queue, thread lifecycle and stale-scan recovery tests."""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

import pytest
from sqlalchemy.orm import Session

from app import models
from app.models import Scan, User
from app.worker import tasks as tasks_module
from app.worker import worker as worker_module

IDLE = {"running": False, "queue_depth": 0, "active_scan_id": None}


def _drain_queue() -> None:
    while True:
        try:
            worker_module.scan_queue.get_nowait()
        except queue.Empty:
            break


@pytest.fixture(autouse=True)
def clean_worker() -> Iterator[None]:
    """Every test starts and ends with a stopped worker and empty queue."""
    worker_module.stop_worker()
    _drain_queue()
    yield
    worker_module.stop_worker()
    _drain_queue()


def _wait_for(predicate, *, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return predicate()


def test_status_is_idle_before_start_and_after_stop() -> None:
    assert worker_module.worker_status() == IDLE
    worker_module.start_worker()
    assert worker_module.worker_status() == {
        "running": True,
        "queue_depth": 0,
        "active_scan_id": None,
    }
    worker_module.stop_worker()
    assert worker_module.worker_status() == IDLE


def test_start_and_stop_are_idempotent_and_single_thread() -> None:
    assert worker_module.start_worker() is None
    assert worker_module.start_worker() is None
    names = [
        thread.name
        for thread in threading.enumerate()
        if thread.name == "codeguardian-scan-worker"
    ]
    assert len(names) == 1

    assert worker_module.stop_worker() is None
    assert worker_module.stop_worker() is None
    assert worker_module.worker_status() == IDLE

    # Restarting after a stop creates a fresh live worker.
    worker_module.start_worker()
    assert worker_module.worker_status()["running"] is True


def test_enqueue_before_start_is_processed_after_start(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processed: list[str] = []

    def fake_process(scan_id: str) -> None:
        processed.append(scan_id)

    monkeypatch.setattr(tasks_module, "process_scan", fake_process)
    worker_module.enqueue_scan("scan-a")
    worker_module.enqueue_scan("scan-b")
    assert worker_module.worker_status() == {
        "running": False,
        "queue_depth": 2,
        "active_scan_id": None,
    }

    worker_module.start_worker()
    assert _wait_for(lambda: processed == ["scan-a", "scan-b"])
    assert _wait_for(
        lambda: worker_module.worker_status()
        == {"running": True, "queue_depth": 0, "active_scan_id": None}
    )


def test_worker_processes_one_scan_at_a_time_in_order(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[str] = []
    release_first = threading.Event()
    entered_first = threading.Event()

    def fake_process(scan_id: str) -> None:
        calls.append(scan_id)
        if scan_id == "first":
            entered_first.set()
            assert release_first.wait(timeout=3.0)

    monkeypatch.setattr(tasks_module, "process_scan", fake_process)
    worker_module.enqueue_scan("first")
    worker_module.enqueue_scan("second")
    worker_module.enqueue_scan("third")
    worker_module.start_worker()

    assert entered_first.wait(timeout=3.0)
    status = worker_module.worker_status()
    assert status == {
        "running": True,
        "queue_depth": 2,
        "active_scan_id": "first",
    }
    # The second job has not begun while the first is still running.
    time.sleep(0.05)
    assert calls == ["first"]

    release_first.set()
    assert _wait_for(lambda: calls == ["first", "second", "third"])
    assert _wait_for(
        lambda: worker_module.worker_status()
        == {"running": True, "queue_depth": 0, "active_scan_id": None}
    )


def test_process_exception_does_not_kill_worker(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    processed: list[str] = []

    def fake_process(scan_id: str) -> None:
        if scan_id == "boom":
            raise RuntimeError("kaboom")
        processed.append(scan_id)

    monkeypatch.setattr(tasks_module, "process_scan", fake_process)
    worker_module.enqueue_scan("boom")
    worker_module.enqueue_scan("ok")
    worker_module.start_worker()

    assert _wait_for(lambda: processed == ["ok"])
    assert _wait_for(
        lambda: worker_module.worker_status()
        == {"running": True, "queue_depth": 0, "active_scan_id": None}
    )


def test_mark_stale_scans_failed_terminalizes_queued_and_running(
    db: Session,
    auth_user: User,
    other_user: User,
    make_scan,
) -> None:
    intake_diag = {
        "code": "UNSUPPORTED_FILE",
        "severity": "warning",
        "stage": "detecting",
        "message": "Skipped unsupported file notes.txt.",
        "file_id": None,
        "filename": "notes.txt",
        "function_name": None,
        "details": None,
    }
    queued = make_scan(
        auth_user,
        status=models.ScanStatus.queued,
        stage="queued",
        progress=0,
        summary={
            "files_total": 2,
            "files_scanned": 1,
            "files_skipped": 1,
            "diagnostics": [intake_diag],
        },
        created_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
    )
    running = make_scan(
        other_user,
        status=models.ScanStatus.running,
        stage="sast",
        progress=20,
        summary={},
        started_at=datetime(2026, 1, 1, 0, 1, tzinfo=timezone.utc),
    )
    untouched_snapshots = []
    for status, stage, progress in (
        (models.ScanStatus.completed, "done", 100),
        (models.ScanStatus.partial, "done", 100),
        (models.ScanStatus.failed, "failed", 100),
    ):
        row = make_scan(
            auth_user,
            status=status,
            stage=stage,
            progress=progress,
            summary={"files_total": 1, "files_scanned": 1},
            error_message="already failed." if status == models.ScanStatus.failed else None,
            completed_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        )
        untouched_snapshots.append(
            (
                row.id,
                row.status,
                row.stage,
                row.progress,
                dict(row.summary),
                row.error_message,
                row.completed_at,
            )
        )

    before = datetime.now(timezone.utc).timestamp()
    count = worker_module.mark_stale_scans_failed()
    after = datetime.now(timezone.utc).timestamp()
    assert count == 2

    db.expire_all()
    expected_message = (
        "Server restarted before the scan finished - resubmit."
    )
    for scan_id in (queued.id, running.id):
        row = db.get(Scan, scan_id)
        assert row is not None
        assert row.status == models.ScanStatus.failed
        assert row.stage == "failed"
        assert row.progress == 100
        assert row.completed_at is not None
        assert row.error_message == expected_message
        summary = row.summary
        assert summary["files_total"] == summary["files_scanned"] + summary["files_skipped"]
        codes = [item["code"] for item in summary["diagnostics"]]
        assert "SERVER_RESTARTED" in codes
        stale_diag = next(
            item for item in summary["diagnostics"] if item["code"] == "SERVER_RESTARTED"
        )
        assert set(stale_diag) == {
            "code",
            "severity",
            "stage",
            "message",
            "file_id",
            "filename",
            "function_name",
            "details",
        }
        assert stale_diag["severity"] in ("warning", "error")
        assert stale_diag["stage"] == "failed"
        assert stale_diag["message"]
        # Terminal summary keys are defensively filled.
        assert summary["findings_total"] == 0
        assert set(summary["findings_by_severity"]) == {
            "critical",
            "high",
            "medium",
            "low",
            "info",
        }
        assert summary["functions_by_band"] == {
            "low": 0,
            "medium": 0,
            "high": 0,
        }
        assert row.started_at == (
            running.started_at if scan_id == running.id else None
        )

    # Intake diagnostics and counts survive stale recovery.
    queued_row = db.get(Scan, queued.id)
    assert queued_row is not None
    assert queued_row.summary["files_total"] == 2
    assert queued_row.summary["files_scanned"] == 1
    assert queued_row.summary["files_skipped"] == 1
    intake = [
        item for item in queued_row.summary["diagnostics"] if item["code"] == "UNSUPPORTED_FILE"
    ]
    assert intake == [intake_diag]

    # Terminal rows are untouched.
    for (
        row_id,
        status,
        stage,
        progress,
        summary,
        error_message,
        completed_at,
    ) in untouched_snapshots:
        stored = db.get(Scan, row_id)
        assert stored is not None
        assert stored.status == status
        assert stored.stage == stage
        assert stored.progress == progress
        assert stored.summary == summary
        assert stored.error_message == error_message
        assert stored.completed_at == completed_at

    # The completed_at timestamp is "now", not a leftover value.
    for scan_id in (queued.id, running.id):
        row = db.get(Scan, scan_id)
        assert row is not None and row.completed_at is not None
        ts = row.completed_at.timestamp()
        assert before - 5 <= ts <= after + 5

    # Idempotent: nothing left to mark.
    assert worker_module.mark_stale_scans_failed() == 0


def test_mark_stale_scans_failed_with_no_rows(db: Session) -> None:
    assert worker_module.mark_stale_scans_failed() == 0
