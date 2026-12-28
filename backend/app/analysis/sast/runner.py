"""Subprocess execution with a fixed argv, no shell, timeout and sanitised env."""

from __future__ import annotations

import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class CommandResult:
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None


def _windows_short_path(path: Path) -> Path:
    """Return the Windows 8.3 alias when available.

    Semgrep's RPC layer places a short-lived socket under ``TEMP``; on Windows
    that path is capped near 108 characters. Deep ``workdir`` paths (such as
    pytest temp directories) otherwise break the scan even though the files
    themselves are well within normal path limits.
    """

    if os.name != "nt":
        return path
    try:
        import ctypes

        buffer = ctypes.create_unicode_buffer(32768)
        length = ctypes.windll.kernel32.GetShortPathNameW(
            str(path), buffer, len(buffer)
        )
    except (AttributeError, OSError, ValueError):
        return path
    if length and buffer.value and len(buffer.value) < len(str(path)):
        return Path(buffer.value)
    return path


def _safe_work_env(workdir: Path, binary: str | None = None) -> dict[str, str]:
    """Build an allow-listed environment; never inherit proxies or tokens."""

    home = workdir / ".tool-home"
    temp = workdir / ".tool-tmp"
    data = workdir / ".tool-data"
    for directory in (home, temp, data):
        directory.mkdir(parents=True, exist_ok=True)
    env_home = _windows_short_path(home)
    env_temp = _windows_short_path(temp)
    env_data = _windows_short_path(data)

    binary_dir = ""
    if binary:
        candidate = Path(binary)
        if candidate.parent != Path("."):
            binary_dir = str(candidate.parent)
    python_dir = str(Path(sys.executable).parent)

    is_windows = os.name == "nt"
    if is_windows:
        system_root = os.environ.get("SystemRoot", r"C:\Windows")
        system32 = os.path.join(system_root, "System32")
        path_parts = [p for p in (binary_dir, python_dir, system32, system_root) if p]
        env: dict[str, str] = {
            "SystemRoot": system_root,
            "WINDIR": os.environ.get("WINDIR", system_root),
            "COMSPEC": os.environ.get("COMSPEC", os.path.join(system_root, "System32", "cmd.exe")),
            "PATHEXT": os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD"),
            "OS": "Windows_NT",
            "PATH": os.pathsep.join(path_parts),
            "HOME": str(env_home),
            "USERPROFILE": str(env_home),
            "HOMEDRIVE": env_home.drive or "C:",
            "HOMEPATH": str(env_home)[len(env_home.drive) :]
            if env_home.drive
            else str(env_home),
            "TEMP": str(env_temp),
            "TMP": str(env_temp),
            "APPDATA": str(env_data),
            "LOCALAPPDATA": str(env_data),
            "PROGRAMDATA": str(env_data),
        }
    else:
        path_parts = [p for p in (binary_dir, python_dir, "/usr/local/bin", "/usr/bin", "/bin") if p]
        env = {
            "PATH": os.pathsep.join(dict.fromkeys(path_parts)),
            "HOME": str(env_home),
            "TMPDIR": str(env_temp),
            "TMP": str(env_temp),
            "TEMP": str(env_temp),
            "XDG_CONFIG_HOME": str(env_data),
            "XDG_CACHE_HOME": str(env_data),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }

    env.update(
        {
            "PYTHONIOENCODING": "utf-8",
            "PYTHONUTF8": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONNOUSERSITE": "1",
            "NO_COLOR": "1",
            "SEMGREP_SEND_METRICS": "off",
            "SEMGREP_ENABLE_VERSION_CHECK": "0",
            "SEMGREP_SKIP_AUTO_INSTALL": "1",
        }
    )
    return env


def build_env(workdir: Path, binary: str | None = None) -> dict[str, str]:
    """Public wrapper used by tests to inspect the sanitised environment."""

    return _safe_work_env(Path(workdir), binary)


def _decode(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def run_command(
    argv: list[str],
    *,
    cwd: Path,
    workdir: Path,
    timeout: float,
    binary: str | None = None,
) -> CommandResult:
    """Run a fixed argument list without a shell and capture its output."""

    env = _safe_work_env(workdir, binary or argv[0])
    try:
        completed = subprocess.run(  # noqa: S603 - fixed argv, shell=False
            argv,
            cwd=str(cwd),
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            shell=False,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return CommandResult(
            returncode=None,
            stdout=_decode(exc.stdout),
            stderr=_decode(exc.stderr),
            timed_out=True,
            error=f"timed out after {timeout:g}s",
        )
    except OSError as exc:
        return CommandResult(
            returncode=None,
            stdout="",
            stderr="",
            timed_out=False,
            error=str(exc),
        )

    return CommandResult(
        returncode=completed.returncode,
        stdout=completed.stdout or "",
        stderr=completed.stderr or "",
    )


__all__ = ["CommandResult", "build_env", "run_command"]
