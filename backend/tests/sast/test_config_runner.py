"""Settings resolution and subprocess runner tests (no external tools needed)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from app.analysis.sast.config import (
    BACKEND_DIR,
    DEFAULT_MAX_FINDINGS,
    DEFAULT_SEMGREP_BIN,
    DEFAULT_TOOL_TIMEOUT_SECONDS,
    load_settings,
)
from app.analysis.sast.runner import build_env, run_command

_SETTING_VARS = (
    "SEMGREP_BIN",
    "SEMGREP_RULES_DIR",
    "EXPLANATIONS_DIR",
    "TOOL_TIMEOUT_SECONDS",
    "MAX_FINDINGS",
)


def _clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in _SETTING_VARS:
        monkeypatch.delenv(name, raising=False)


def test_load_settings_defaults_are_backend_relative(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_env(monkeypatch)
    settings = load_settings()

    assert BACKEND_DIR == Path(__file__).resolve().parents[2]
    assert settings.semgrep_bin == DEFAULT_SEMGREP_BIN == "semgrep"
    assert settings.semgrep_rules_dir == BACKEND_DIR / "rules" / "semgrep"
    assert settings.explanations_dir == BACKEND_DIR / "rules" / "explanations"
    assert settings.tool_timeout_seconds == DEFAULT_TOOL_TIMEOUT_SECONDS == 45.0
    assert settings.max_findings == DEFAULT_MAX_FINDINGS == 200


def test_load_settings_env_overrides_and_relative_dirs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("SEMGREP_BIN", "C:/tools/semgrep.exe")
    monkeypatch.setenv("SEMGREP_RULES_DIR", "custom/rules")
    monkeypatch.setenv("EXPLANATIONS_DIR", "custom/explanations")
    monkeypatch.setenv("TOOL_TIMEOUT_SECONDS", "12.5")
    monkeypatch.setenv("MAX_FINDINGS", "7")

    settings = load_settings()

    assert settings.semgrep_bin == "C:/tools/semgrep.exe"
    assert settings.semgrep_rules_dir == BACKEND_DIR / "custom" / "rules"
    assert settings.explanations_dir == BACKEND_DIR / "custom" / "explanations"
    assert settings.tool_timeout_seconds == 12.5
    assert settings.max_findings == 7


def test_load_settings_accepts_absolute_dirs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    _clear_settings_env(monkeypatch)
    rules = tmp_path / "rules"
    explanations = tmp_path / "explanations"
    monkeypatch.setenv("SEMGREP_RULES_DIR", str(rules))
    monkeypatch.setenv("EXPLANATIONS_DIR", str(explanations))

    settings = load_settings()

    assert settings.semgrep_rules_dir == rules
    assert settings.explanations_dir == explanations


@pytest.mark.parametrize(
    ("timeout_raw", "max_raw"),
    [
        ("", ""),
        ("not-a-number", "abc"),
        ("-5", "-1"),
        ("0", "1.5"),
    ],
)
def test_load_settings_invalid_values_fall_back_to_defaults(
    monkeypatch: pytest.MonkeyPatch, timeout_raw: str, max_raw: str
) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("TOOL_TIMEOUT_SECONDS", timeout_raw)
    monkeypatch.setenv("MAX_FINDINGS", max_raw)

    settings = load_settings()

    assert settings.tool_timeout_seconds == DEFAULT_TOOL_TIMEOUT_SECONDS
    assert settings.max_findings == DEFAULT_MAX_FINDINGS


def test_load_settings_allows_zero_max_findings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _clear_settings_env(monkeypatch)
    monkeypatch.setenv("MAX_FINDINGS", "0")

    assert load_settings().max_findings == 0


def test_build_env_is_sanitised_and_workdir_local(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    sentinel_path = str(tmp_path / "ambient-sentinel-bin")
    monkeypatch.setenv("PATH", sentinel_path)
    monkeypatch.setenv("HTTPS_PROXY", "http://proxy.invalid:8080")
    monkeypatch.setenv("HTTP_PROXY", "http://proxy.invalid:8080")
    monkeypatch.setenv("ALL_PROXY", "socks5://proxy.invalid:1080")
    monkeypatch.setenv("NO_PROXY", "localhost")
    monkeypatch.setenv("SEMGREP_APP_TOKEN", "do-not-leak")
    monkeypatch.setenv("SEMGREP_SETTINGS_FILE", str(tmp_path / "settings.yml"))
    monkeypatch.setenv("SEMGREP_SEND_METRICS", "on")
    monkeypatch.setenv("CUSTOM_SECRET", "do-not-leak")

    workdir = tmp_path / "work"
    binary = str(tmp_path / "tools" / "semgrep.exe")
    env = build_env(workdir, binary)

    lowered = {key.lower() for key in env}
    for forbidden in (
        "http_proxy",
        "https_proxy",
        "all_proxy",
        "no_proxy",
        "semgrep_app_token",
        "semgrep_settings_file",
        "custom_secret",
    ):
        assert forbidden not in lowered
    assert "do-not-leak" not in " ".join(env.values())
    assert sentinel_path not in env.get("PATH", "")
    assert env["SEMGREP_SEND_METRICS"] == "off"
    assert env["SEMGREP_ENABLE_VERSION_CHECK"] == "0"
    assert env["SEMGREP_SKIP_AUTO_INSTALL"] == "1"
    assert env["PYTHONUTF8"] == "1"

    home = Path(env["HOME"])
    temp = Path(env.get("TEMP") or env.get("TMPDIR") or env["TMP"])
    # On Windows the paths may be 8.3 aliases of the same workdir-local dirs.
    assert home.resolve() == (workdir / ".tool-home").resolve()
    assert temp.resolve() == (workdir / ".tool-tmp").resolve()
    assert home.is_dir() and temp.is_dir()
    assert str(Path(sys.executable).parent) in env["PATH"]
    assert str(tmp_path / "tools") in env["PATH"]


def test_run_command_captures_output_and_uses_cwd(tmp_path: Path) -> None:
    workdir = tmp_path / "work"
    cwd = tmp_path / "cwd"
    workdir.mkdir()
    cwd.mkdir()

    result = run_command(
        [sys.executable, "-c", "import os, sys; print(os.getcwd()); print(sys.argv[1])", "ok"],
        cwd=cwd,
        workdir=workdir,
        timeout=20,
    )

    assert result.timed_out is False
    assert result.error is None
    assert result.returncode == 0
    lines = result.stdout.strip().splitlines()
    assert Path(lines[0]).resolve() == cwd.resolve()
    assert lines[1] == "ok"


def test_run_command_reports_timeout(tmp_path: Path) -> None:
    result = run_command(
        [sys.executable, "-c", "import time; time.sleep(10)"],
        cwd=tmp_path,
        workdir=tmp_path,
        timeout=0.4,
    )

    assert result.timed_out is True
    assert result.returncode is None
    assert result.error and "timed out" in result.error


def test_run_command_reports_missing_binary(tmp_path: Path) -> None:
    missing = tmp_path / ("missing-tool.exe" if os.name == "nt" else "missing-tool")
    result = run_command(
        [str(missing)],
        cwd=tmp_path,
        workdir=tmp_path,
        timeout=5,
    )

    assert result.timed_out is False
    assert result.returncode is None
    assert result.error
