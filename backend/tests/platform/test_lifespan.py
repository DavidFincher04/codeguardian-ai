"""Lifespan worker hooks are called safely and never block API startup."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.worker import worker as worker_module


def test_lifespan_calls_worker_hooks_in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    events: list[str] = []

    def mark_stale() -> int:
        events.append("mark_stale_scans_failed")
        return 0

    def start() -> None:
        events.append("start_worker")

    def stop() -> None:
        events.append("stop_worker")

    monkeypatch.setattr(worker_module, "mark_stale_scans_failed", mark_stale)
    monkeypatch.setattr(worker_module, "start_worker", start)
    monkeypatch.setattr(worker_module, "stop_worker", stop)

    application = create_app()
    with TestClient(application) as client:
        assert events == ["mark_stale_scans_failed", "start_worker"]
        response = client.get("/api/v1/health")
        assert response.status_code == 200, response.text
    assert events == ["mark_stale_scans_failed", "start_worker", "stop_worker"]


@pytest.mark.parametrize("failing_hook", ["mark_stale_scans_failed", "start_worker"])
def test_app_starts_when_worker_startup_raises(
    monkeypatch: pytest.MonkeyPatch, failing_hook: str
) -> None:
    events: list[str] = []

    def mark_stale() -> int:
        events.append("mark_stale_scans_failed")
        if failing_hook == "mark_stale_scans_failed":
            raise RuntimeError("worker stale recovery failed")
        return 0

    def start() -> None:
        events.append("start_worker")
        if failing_hook == "start_worker":
            raise RuntimeError("worker start failed")

    def stop() -> None:
        events.append("stop_worker")

    monkeypatch.setattr(worker_module, "mark_stale_scans_failed", mark_stale)
    monkeypatch.setattr(worker_module, "start_worker", start)
    monkeypatch.setattr(worker_module, "stop_worker", stop)

    application = create_app()
    with TestClient(application) as client:
        response = client.get("/api/v1/health")
        assert response.status_code == 200, response.text
        assert response.json()["status"] in {"ok", "degraded"}

    assert "mark_stale_scans_failed" in events
    assert "stop_worker" in events
    if failing_hook == "start_worker":
        assert "start_worker" in events


def test_shutdown_worker_exception_does_not_crash_app(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    events: list[str] = []
    monkeypatch.setattr(
        worker_module,
        "mark_stale_scans_failed",
        lambda: events.append("mark") or 0,
    )
    monkeypatch.setattr(
        worker_module, "start_worker", lambda: events.append("start")
    )

    def stop() -> None:
        events.append("stop")
        raise RuntimeError("worker stop failed")

    monkeypatch.setattr(worker_module, "stop_worker", stop)

    application = create_app()
    with TestClient(application) as client:
        assert client.get("/api/v1/health").status_code == 200
    assert events == ["mark", "start", "stop"]
