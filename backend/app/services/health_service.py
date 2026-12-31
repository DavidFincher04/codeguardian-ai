"""Truthful health probes for ``GET /api/v1/health`` (owner W1).

Contract: ``docs/workstreams.md`` §2.3 and ``docs/contracts/api.md``.

The endpoint always returns ``200`` and never raises. ``status`` is ``"ok"``
only when all five checks are ok:

* ``database`` — ``SELECT 1`` through the application's SQLAlchemy engine.
* ``worker`` — ``app.worker.worker.worker_status()``; not ok when the worker
  module or function is unavailable or the worker thread is not running.
* ``model`` — ``app.analysis.ml.artifact_status(settings.model_artifact_dir)``.
* ``semgrep`` / ``bandit`` — executable/package availability and version,
  cached in-process so health checks do not spawn a subprocess every request.

A missing model artifact or missing SAST tool is reported as not ok and never
fails application startup. Probe details never include credentials or URLs.
"""

from __future__ import annotations

import importlib
import importlib.metadata
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import settings as app_settings
from app.schemas.scans import (
    BanditCheck,
    DatabaseCheck,
    HealthChecks,
    HealthResponse,
    ModelCheck,
    SemgrepCheck,
    WorkerCheck,
)

_VERSION_PATTERN = re.compile(r"\b(\d+\.\d+(?:\.\d+)?(?:[-+][0-9A-Za-z.-]+)?)\b")
_MAX_HEALTH_TOOL_TIMEOUT_SECONDS = 10


@dataclass(frozen=True)
class _ToolResult:
    ok: bool
    version: str | None
    detail: str | None = None


_TOOL_CACHE: dict[tuple[str, str, str], _ToolResult] = {}
_TOOL_CACHE_LOCK = threading.Lock()


def reset_health_cache() -> None:
    """Clear the in-process tool-version cache (used by tests)."""
    with _TOOL_CACHE_LOCK:
        _TOOL_CACHE.clear()


def _error_detail(prefix: str, exc: BaseException) -> str:
    """Return a safe, public detail string (no message, URL or credentials)."""
    return f"{prefix} ({type(exc).__name__})"


# ---------------------------------------------------------------------------
# Individual probes — every probe catches its own failures and never raises.
# ---------------------------------------------------------------------------


def _probe_database() -> DatabaseCheck:
    try:
        from sqlalchemy import text

        from app import db

        with db.engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return DatabaseCheck(ok=True)
    except Exception as exc:  # noqa: BLE001 - health probes must never raise
        return DatabaseCheck(ok=False, detail=_error_detail("database check failed", exc))


def _probe_worker() -> WorkerCheck:
    try:
        module = importlib.import_module("app.worker.worker")
        status_fn = getattr(module, "worker_status", None)
        if not callable(status_fn):
            return WorkerCheck(ok=False, queue_depth=0, active_scan_id=None)
        status = status_fn()
        if not isinstance(status, Mapping):
            return WorkerCheck(ok=False, queue_depth=0, active_scan_id=None)

        running = status.get("running") is True
        raw_depth = status.get("queue_depth", 0)
        if isinstance(raw_depth, bool) or not isinstance(raw_depth, int) or raw_depth < 0:
            queue_depth = 0
        else:
            queue_depth = raw_depth
        raw_active = status.get("active_scan_id")
        active_scan_id = raw_active if isinstance(raw_active, str) else None
        return WorkerCheck(
            ok=running,
            queue_depth=queue_depth,
            active_scan_id=active_scan_id,
        )
    except Exception:  # noqa: BLE001 - missing/broken worker module is not ok
        return WorkerCheck(ok=False, queue_depth=0, active_scan_id=None)


def _probe_model(artifact_dir: Path | str) -> ModelCheck:
    try:
        from app.analysis.ml import artifact_status

        status = artifact_status(Path(artifact_dir))
        version = status.model_version if isinstance(status.model_version, str) else None
        detail = status.detail if isinstance(status.detail, str) else None
        return ModelCheck(ok=bool(status.ok), model_version=version, detail=detail)
    except Exception as exc:  # noqa: BLE001 - health probes must never raise
        return ModelCheck(
            ok=False,
            model_version=None,
            detail=_error_detail("model check failed", exc),
        )


def _resolve_executable(spec: str) -> str | None:
    """Resolve an executable name or path without raising."""
    candidate = (spec or "").strip()
    if not candidate:
        return None
    if any(sep in candidate for sep in ("/", "\\")):
        path = Path(candidate)
        return str(path) if path.is_file() else None
    found = shutil.which(candidate)
    if found is not None:
        return found
    # Console scripts installed by pip/uv live beside the running interpreter
    # even when its Scripts/bin directory is not on PATH (e.g. a venv that was
    # invoked by full path). Check there before falling back to ``-m module``,
    # because some tools (Semgrep >= 1.38) refuse to run via ``-m``.
    interpreter_dir = Path(sys.executable).resolve().parent
    suffixes = (".exe", ".cmd", ".bat", "") if sys.platform == "win32" else ("",)
    for suffix in suffixes:
        sibling = interpreter_dir / f"{candidate}{suffix}"
        if sibling.is_file():
            return str(sibling)
    return None


def _parse_version(output: str, fallback: str | None = None) -> str | None:
    match = _VERSION_PATTERN.search(output or "")
    if match:
        return match.group(1)
    return fallback


def _run_version_command(
    command: list[str], timeout_seconds: float
) -> tuple[bool, str, str]:
    """Run ``command --version``-style command. Returns (ok, output, detail)."""
    try:
        completed = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return False, "", "version check timed out"
    except OSError as exc:
        return False, "", f"could not execute: {type(exc).__name__}"
    except Exception as exc:  # noqa: BLE001 - health probes must never raise
        return False, "", f"version check failed: {type(exc).__name__}"

    output = f"{completed.stdout or ''}\n{completed.stderr or ''}".strip()
    if completed.returncode != 0:
        return False, output, f"version command exited with code {completed.returncode}"
    if not output:
        return False, output, "version command returned no output"
    return True, output, ""


def _probe_tool(
    *,
    tool: str,
    executable_spec: str,
    package_name: str,
    timeout_seconds: float,
) -> _ToolResult:
    """Probe a SAST tool's availability and version, cached in-process."""
    timeout = max(1.0, min(float(timeout_seconds), _MAX_HEALTH_TOOL_TIMEOUT_SECONDS))
    cache_key = (tool, executable_spec, f"{timeout:g}")
    with _TOOL_CACHE_LOCK:
        cached = _TOOL_CACHE.get(cache_key)
    if cached is not None:
        return cached

    result = _probe_tool_uncached(
        tool=tool,
        executable_spec=executable_spec,
        package_name=package_name,
        timeout=timeout,
    )
    with _TOOL_CACHE_LOCK:
        _TOOL_CACHE[cache_key] = result
    return result


def _probe_tool_uncached(
    *, tool: str, executable_spec: str, package_name: str, timeout: float
) -> _ToolResult:
    executable = _resolve_executable(executable_spec)
    try:
        package_version: str | None = importlib.metadata.version(package_name)
    except importlib.metadata.PackageNotFoundError:
        package_version = None
    except Exception:  # noqa: BLE001 - metadata failures mean unavailable
        package_version = None

    # Fast path: an installed distribution plus a resolvable console script is
    # a truthful availability check without spawning a slow ``--version``
    # process (Semgrep's CLI startup can exceed the health timeout on a
    # 0.1-CPU free instance). Scans still report real tool failures.
    if executable is not None and package_version is not None:
        return _ToolResult(ok=True, version=package_version)

    if executable is not None:
        ok, output, detail = _run_version_command([executable, "--version"], timeout)
        if ok:
            version = _parse_version(output)
            if version is None:
                return _ToolResult(
                    ok=False,
                    version=None,
                    detail=f"{tool} version could not be parsed",
                )
            return _ToolResult(ok=True, version=version)
        return _ToolResult(ok=False, version=None, detail=f"{tool} {detail}")

    # Fallback: the Python package may be importable as a module even when its
    # console script is not on PATH. Treat it as available only if the module
    # actually runs and reports a version.
    if package_version is not None:
        ok, output, detail = _run_version_command(
            [sys.executable, "-m", package_name, "--version"], timeout
        )
        if ok:
            version = _parse_version(output, fallback=package_version)
            return _ToolResult(ok=True, version=version)
        return _ToolResult(ok=False, version=None, detail=f"{tool} {detail}")

    return _ToolResult(
        ok=False,
        version=None,
        detail=f"{tool} executable not found ({executable_spec or 'unset'})",
    )


def _probe_semgrep(settings_obj: Any | None = None) -> SemgrepCheck:
    try:
        active = app_settings if settings_obj is None else settings_obj
        spec = str(getattr(active, "semgrep_bin", "semgrep") or "semgrep")
        timeout = getattr(active, "tool_timeout_seconds", 45)
        result = _probe_tool(
            tool="semgrep",
            executable_spec=spec,
            package_name="semgrep",
            timeout_seconds=float(timeout),
        )
        return SemgrepCheck(ok=result.ok, version=result.version, detail=result.detail)
    except Exception as exc:  # noqa: BLE001 - health probes must never raise
        return SemgrepCheck(
            ok=False,
            version=None,
            detail=_error_detail("semgrep check failed", exc),
        )


def _probe_bandit(settings_obj: Any | None = None) -> BanditCheck:
    try:
        active = app_settings if settings_obj is None else settings_obj
        timeout = getattr(active, "tool_timeout_seconds", 45)
        result = _probe_tool(
            tool="bandit",
            executable_spec="bandit",
            package_name="bandit",
            timeout_seconds=float(timeout),
        )
        return BanditCheck(ok=result.ok, version=result.version, detail=result.detail)
    except Exception as exc:  # noqa: BLE001 - health probes must never raise
        return BanditCheck(
            ok=False,
            version=None,
            detail=_error_detail("bandit check failed", exc),
        )


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------


def _safe_probe(fallback: Any, probe: Callable[..., Any], *args: Any) -> Any:
    try:
        return probe(*args)
    except Exception as exc:  # noqa: BLE001 - defensive outer guard
        # Rebuild a fallback with a safe detail when possible.
        try:
            return fallback(detail=_error_detail("health probe failed", exc))
        except Exception:
            return fallback


def get_health() -> HealthResponse:
    """Run all five probes and return a ``HealthResponse``. Never raises."""
    try:
        database = _safe_probe(
            lambda **kw: DatabaseCheck(ok=False, **kw),
            _probe_database,
        )
        worker = _safe_probe(
            lambda **kw: WorkerCheck(ok=False, queue_depth=0, active_scan_id=None),
            _probe_worker,
        )
        model = _safe_probe(
            lambda **kw: ModelCheck(ok=False, model_version=None, **kw),
            _probe_model,
            app_settings.model_artifact_dir,
        )
        semgrep = _safe_probe(
            lambda **kw: SemgrepCheck(ok=False, version=None, **kw),
            _probe_semgrep,
        )
        bandit = _safe_probe(
            lambda **kw: BanditCheck(ok=False, version=None, **kw),
            _probe_bandit,
        )

        checks = HealthChecks(
            database=database,
            worker=worker,
            model=model,
            semgrep=semgrep,
            bandit=bandit,
        )
        all_ok = all(
            (
                database.ok,
                worker.ok,
                model.ok,
                semgrep.ok,
                bandit.ok,
            )
        )
        return HealthResponse(status="ok" if all_ok else "degraded", checks=checks)
    except Exception:
        return HealthResponse(
            status="degraded",
            checks=HealthChecks(
                database=DatabaseCheck(ok=False, detail="health check unavailable"),
                worker=WorkerCheck(ok=False, queue_depth=0, active_scan_id=None),
                model=ModelCheck(
                    ok=False, model_version=None, detail="health check unavailable"
                ),
                semgrep=SemgrepCheck(
                    ok=False, version=None, detail="health check unavailable"
                ),
                bandit=BanditCheck(
                    ok=False, version=None, detail="health check unavailable"
                ),
            ),
        )


__all__ = [
    "get_health",
    "reset_health_cache",
]
