"""Tests for GET /api/v1/health and health_service probes (owner W1).

These tests are standalone: they build a minimal FastAPI app containing only
the health router, monkeypatch every probe, and never touch a real database,
model artifact, Semgrep or Bandit installation.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app import db
from app.analysis.ml import ArtifactStatus
from app.api.v1 import health as health_router_module
from app.schemas.scans import (
    BanditCheck,
    DatabaseCheck,
    ModelCheck,
    SemgrepCheck,
    WorkerCheck,
)
from app.services import health_service


@pytest.fixture(autouse=True)
def _clear_tool_cache() -> Any:
    health_service.reset_health_cache()
    yield
    health_service.reset_health_cache()


@pytest.fixture
def client() -> TestClient:
    application = FastAPI()
    application.include_router(health_router_module.router, prefix="/api/v1")
    return TestClient(application)


def patch_all_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        health_service, "_probe_database", lambda: DatabaseCheck(ok=True)
    )
    monkeypatch.setattr(
        health_service,
        "_probe_worker",
        lambda: WorkerCheck(ok=True, queue_depth=2, active_scan_id=None),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_model",
        lambda _artifact_dir: ModelCheck(ok=True, model_version="cag-gnn-v1"),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_semgrep",
        lambda: SemgrepCheck(ok=True, version="1.95.0"),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_bandit",
        lambda: BanditCheck(ok=True, version="1.8.6"),
    )


# ---------------------------------------------------------------------------
# Endpoint shape, status and no-auth behaviour
# ---------------------------------------------------------------------------


def test_health_all_ok_returns_200_and_ok_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_all_ok(monkeypatch)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body == {
        "status": "ok",
        "checks": {
            "database": {"ok": True, "detail": None},
            "worker": {"ok": True, "queue_depth": 2, "active_scan_id": None},
            "model": {"ok": True, "model_version": "cag-gnn-v1", "detail": None},
            "semgrep": {"ok": True, "version": "1.95.0", "detail": None},
            "bandit": {"ok": True, "version": "1.8.6", "detail": None},
        },
    }
    assert set(body["checks"]) == {
        "database",
        "worker",
        "model",
        "semgrep",
        "bandit",
    }


def test_health_requires_no_authentication(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    patch_all_ok(monkeypatch)

    # No cookies, no Authorization header, no CSRF token.
    response = client.get("/api/v1/health", headers={})

    assert response.status_code == 200
    schema = client.app.openapi()  # type: ignore[union-attr]
    health_operation = schema["paths"]["/api/v1/health"]["get"]
    assert "security" not in health_operation


@pytest.mark.parametrize(
    ("failing_probe", "replacement"),
    [
        (
            "_probe_database",
            lambda: DatabaseCheck(ok=False, detail="database check failed (OperationalError)"),
        ),
        (
            "_probe_worker",
            lambda: WorkerCheck(ok=False, queue_depth=3, active_scan_id="scan-1"),
        ),
        (
            "_probe_model",
            lambda _artifact_dir: ModelCheck(
                ok=False, model_version=None, detail="not implemented"
            ),
        ),
        (
            "_probe_semgrep",
            lambda: SemgrepCheck(
                ok=False, version=None, detail="semgrep executable not found (semgrep)"
            ),
        ),
        (
            "_probe_bandit",
            lambda: BanditCheck(
                ok=False, version=None, detail="bandit executable not found (bandit)"
            ),
        ),
    ],
)
def test_any_failing_check_makes_health_degraded_but_still_200(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    failing_probe: str,
    replacement: Any,
) -> None:
    patch_all_ok(monkeypatch)
    monkeypatch.setattr(health_service, failing_probe, replacement)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    failing_name = failing_probe.removeprefix("_probe_")
    assert body["checks"][failing_name]["ok"] is False
    for name in ("database", "worker", "model", "semgrep", "bandit"):
        if name != failing_name:
            assert body["checks"][name]["ok"] is True


def test_health_never_raises_when_every_probe_raises(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_args: Any, **_kwargs: Any) -> Any:
        raise RuntimeError("probe exploded with postgresql://user:secret@host/db")

    for name in (
        "_probe_database",
        "_probe_worker",
        "_probe_model",
        "_probe_semgrep",
        "_probe_bandit",
    ):
        monkeypatch.setattr(health_service, name, boom)

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert all(check["ok"] is False for check in body["checks"].values())
    assert body["checks"]["worker"] == {
        "ok": False,
        "queue_depth": 0,
        "active_scan_id": None,
    }
    assert "secret" not in response.text
    # database/model/tools include a safe exception class name in detail.
    assert "RuntimeError" in body["checks"]["database"]["detail"]


def test_missing_model_artifact_and_missing_semgrep_do_not_raise_or_block_startup(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Simulate a clean deployment: DB + worker ok, model directory absent,
    # Semgrep/Bandit not installed.
    monkeypatch.setattr(
        health_service, "_probe_database", lambda: DatabaseCheck(ok=True)
    )
    monkeypatch.setattr(
        health_service,
        "_probe_worker",
        lambda: WorkerCheck(ok=True, queue_depth=0, active_scan_id=None),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_model",
        lambda _artifact_dir: health_service._probe_model(tmp_path / "does-not-exist"),
    )
    monkeypatch.setattr(health_service.shutil, "which", lambda _name: None)
    monkeypatch.setattr(
        health_service.importlib.metadata,
        "version",
        lambda _name: (_ for _ in ()).throw(
            health_service.importlib.metadata.PackageNotFoundError("missing")
        ),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_semgrep",
        lambda: health_service._probe_semgrep(
            SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
        ),
    )
    monkeypatch.setattr(
        health_service,
        "_probe_bandit",
        lambda: health_service._probe_bandit(
            SimpleNamespace(tool_timeout_seconds=5)
        ),
    )

    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["database"]["ok"] is True
    assert body["checks"]["worker"]["ok"] is True
    assert body["checks"]["model"]["ok"] is False
    assert body["checks"]["semgrep"]["ok"] is False
    assert body["checks"]["semgrep"]["version"] is None
    assert body["checks"]["bandit"]["ok"] is False
    assert body["checks"]["bandit"]["version"] is None


# ---------------------------------------------------------------------------
# Database probe
# ---------------------------------------------------------------------------


class _FakeConnection:
    def __init__(self, engine: "_FakeEngine") -> None:
        self.engine = engine

    def __enter__(self) -> "_FakeConnection":
        return self

    def __exit__(self, *_exc: Any) -> bool:
        return False

    def execute(self, statement: Any) -> None:
        self.engine.statements.append(str(statement))
        if self.engine.error is not None:
            raise self.engine.error


class _FakeEngine:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.statements: list[str] = []

    def connect(self) -> _FakeConnection:
        return _FakeConnection(self)


def test_database_probe_runs_select_1(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = _FakeEngine()
    monkeypatch.setattr(db, "engine", engine)

    result = health_service._probe_database()

    assert result.ok is True
    assert result.detail is None
    assert engine.statements == ["SELECT 1"]


def test_database_probe_failure_is_reported_without_leaking_details(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine = _FakeEngine(
        RuntimeError("could not connect to postgresql://user:supersecret@db:5432/x")
    )
    monkeypatch.setattr(db, "engine", engine)

    result = health_service._probe_database()

    assert result.ok is False
    assert result.detail is not None
    assert "RuntimeError" in result.detail
    assert "supersecret" not in result.detail


# ---------------------------------------------------------------------------
# Worker probe
# ---------------------------------------------------------------------------


def test_worker_probe_reports_running_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_module = SimpleNamespace(
        worker_status=lambda: {
            "running": True,
            "queue_depth": 4,
            "active_scan_id": "scan-123",
        }
    )
    monkeypatch.setattr(
        health_service, "importlib", SimpleNamespace(import_module=lambda _name: fake_module)
    )

    result = health_service._probe_worker()

    assert result == WorkerCheck(ok=True, queue_depth=4, active_scan_id="scan-123")


def test_worker_probe_missing_module_or_function_is_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing_module(_name: str) -> Any:
        raise ImportError("no worker module")

    monkeypatch.setattr(
        health_service, "importlib", SimpleNamespace(import_module=missing_module)
    )
    assert health_service._probe_worker() == WorkerCheck(
        ok=False, queue_depth=0, active_scan_id=None
    )

    fake_module = SimpleNamespace()
    monkeypatch.setattr(
        health_service, "importlib", SimpleNamespace(import_module=lambda _name: fake_module)
    )
    assert health_service._probe_worker() == WorkerCheck(
        ok=False, queue_depth=0, active_scan_id=None
    )


def test_worker_probe_placeholder_reports_not_running() -> None:
    # The W0 worker placeholder returns running=False; health must be honest.
    result = health_service._probe_worker()
    assert result.ok is False
    assert result.queue_depth == 0
    assert result.active_scan_id is None


# ---------------------------------------------------------------------------
# Model probe
# ---------------------------------------------------------------------------


def test_model_probe_uses_artifact_status(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    calls: list[Path] = []

    def fake_artifact_status(path: Path) -> ArtifactStatus:
        calls.append(path)
        return ArtifactStatus(ok=True, model_version="cag-gnn-v1", detail=None)

    monkeypatch.setattr("app.analysis.ml.artifact_status", fake_artifact_status)

    result = health_service._probe_model(tmp_path / "artifact")

    assert result == ModelCheck(ok=True, model_version="cag-gnn-v1", detail=None)
    assert calls == [tmp_path / "artifact"]


def test_model_probe_exception_is_reported_safely(monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(_path: Path) -> Any:
        raise ValueError("corrupt artifact /secret/path")

    monkeypatch.setattr("app.analysis.ml.artifact_status", boom)

    result = health_service._probe_model(Path("/tmp/artifact"))

    assert result.ok is False
    assert result.model_version is None
    assert result.detail is not None
    assert "ValueError" in result.detail
    assert "/secret/path" not in result.detail


# ---------------------------------------------------------------------------
# Semgrep / Bandit probes, version parsing and in-process cache
# ---------------------------------------------------------------------------


def _completed(returncode: int = 0, stdout: str = "", stderr: str = "") -> Any:
    return subprocess.CompletedProcess(
        args=["tool", "--version"], returncode=returncode, stdout=stdout, stderr=stderr
    )


def _no_package_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        health_service.importlib.metadata,
        "version",
        lambda _name: (_ for _ in ()).throw(
            health_service.importlib.metadata.PackageNotFoundError("missing")
        ),
    )


def test_tool_probe_prefers_installed_metadata_without_subprocess(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(health_service.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        health_service.importlib.metadata, "version", lambda _name: "1.190.0"
    )

    def fail_run(*_args: Any, **_kwargs: Any) -> Any:
        raise AssertionError("installed metadata fast path must not spawn a subprocess")

    monkeypatch.setattr(health_service.subprocess, "run", fail_run)

    result = health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
    )

    assert result == SemgrepCheck(ok=True, version="1.190.0", detail=None)


def test_semgrep_probe_parses_version_and_caches_in_process(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(command: list[str], **kwargs: Any) -> Any:
        calls.append(command)
        assert kwargs["shell"] is False
        assert kwargs["timeout"] == 5.0
        return _completed(stdout="1.95.0\n")

    _no_package_metadata(monkeypatch)
    monkeypatch.setattr(health_service.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(health_service.subprocess, "run", fake_run)
    settings = SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)

    first = health_service._probe_semgrep(settings)
    second = health_service._probe_semgrep(settings)

    assert first == SemgrepCheck(ok=True, version="1.95.0", detail=None)
    assert second == first
    assert calls == [["/usr/bin/semgrep", "--version"]]

    health_service.reset_health_cache()
    health_service._probe_semgrep(settings)
    assert len(calls) == 2


def test_bandit_probe_parses_version_from_multiline_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_package_metadata(monkeypatch)
    monkeypatch.setattr(health_service.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        health_service.subprocess,
        "run",
        lambda *_a, **_k: _completed(
            stdout="bandit 1.8.6\n  python version = 3.12.13 (main)\n"
        ),
    )
    settings = SimpleNamespace(tool_timeout_seconds=5)

    result = health_service._probe_bandit(settings)

    assert result == BanditCheck(ok=True, version="1.8.6", detail=None)


def test_tool_probe_missing_executable_and_package_is_not_ok(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(health_service.shutil, "which", lambda _name: None)
    # Isolate from any console script installed beside the real interpreter.
    monkeypatch.setattr(health_service.sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr(
        health_service.importlib.metadata,
        "version",
        lambda _name: (_ for _ in ()).throw(
            health_service.importlib.metadata.PackageNotFoundError("missing")
        ),
    )

    result = health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
    )

    assert result.ok is False
    assert result.version is None
    assert result.detail is not None
    assert "not found" in result.detail


def test_resolve_executable_finds_console_script_beside_interpreter(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_python = tmp_path / "python"
    fake_python.write_text("")
    script_name = "semgrep.exe" if sys.platform == "win32" else "semgrep"
    (tmp_path / script_name).write_text("")
    monkeypatch.setattr(health_service.shutil, "which", lambda _name: None)
    monkeypatch.setattr(health_service.sys, "executable", str(fake_python))

    assert health_service._resolve_executable("semgrep") == str(tmp_path / script_name)


def test_semgrep_probe_uses_script_beside_interpreter_when_not_on_path(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    fake_python = tmp_path / "python"
    fake_python.write_text("")
    script_name = "semgrep.exe" if sys.platform == "win32" else "semgrep"
    script = tmp_path / script_name
    script.write_text("")
    commands: list[list[str]] = []
    _no_package_metadata(monkeypatch)
    monkeypatch.setattr(health_service.shutil, "which", lambda _name: None)
    monkeypatch.setattr(health_service.sys, "executable", str(fake_python))
    monkeypatch.setattr(
        health_service.subprocess,
        "run",
        lambda command, **_k: (commands.append(command), _completed(stdout="1.190.0\n"))[1],
    )

    result = health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
    )

    assert result == SemgrepCheck(ok=True, version="1.190.0", detail=None)
    assert commands == [[str(script), "--version"]]


def test_tool_probe_falls_back_to_python_module_when_script_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    commands: list[list[str]] = []
    monkeypatch.setattr(health_service.shutil, "which", lambda _name: None)
    # Isolate from any console script installed beside the real interpreter.
    monkeypatch.setattr(health_service.sys, "executable", str(tmp_path / "python"))
    monkeypatch.setattr(
        health_service.importlib.metadata, "version", lambda _name: "1.8.6"
    )

    def fake_run(command: list[str], **_kwargs: Any) -> Any:
        commands.append(command)
        return _completed(stdout="bandit 1.8.6\n")

    monkeypatch.setattr(health_service.subprocess, "run", fake_run)

    result = health_service._probe_bandit(SimpleNamespace(tool_timeout_seconds=5))

    assert result == BanditCheck(ok=True, version="1.8.6", detail=None)
    assert len(commands) == 1
    assert commands[0][1:] == ["-m", "bandit", "--version"]


def test_tool_probe_nonzero_exit_and_timeout_are_not_ok(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _no_package_metadata(monkeypatch)
    monkeypatch.setattr(health_service.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(
        health_service.subprocess, "run", lambda *_a, **_k: _completed(returncode=2)
    )
    failed = health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
    )
    assert failed.ok is False
    assert failed.version is None
    assert failed.detail is not None and "exited with code 2" in failed.detail

    health_service.reset_health_cache()

    def timeout(*_args: Any, **_kwargs: Any) -> Any:
        raise subprocess.TimeoutExpired(cmd=["semgrep", "--version"], timeout=5)

    monkeypatch.setattr(health_service.subprocess, "run", timeout)
    timed_out = health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=5)
    )
    assert timed_out.ok is False
    assert timed_out.version is None
    assert timed_out.detail is not None and "timed out" in timed_out.detail


def test_tool_probe_timeout_is_capped_for_health(monkeypatch: pytest.MonkeyPatch) -> None:
    seen_timeouts: list[float] = []

    def fake_run(_command: list[str], **kwargs: Any) -> Any:
        seen_timeouts.append(kwargs["timeout"])
        return _completed(stdout="1.95.0\n")

    _no_package_metadata(monkeypatch)
    monkeypatch.setattr(health_service.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(health_service.subprocess, "run", fake_run)

    health_service._probe_semgrep(
        SimpleNamespace(semgrep_bin="semgrep", tool_timeout_seconds=45)
    )
    assert seen_timeouts == [10.0]
