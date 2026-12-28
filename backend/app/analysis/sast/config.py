"""Local SAST settings resolved from the environment (W4).

W4 runs before W2's settings module exists, so this module deliberately does
not import ``app.core.config``. Defaults are resolved relative to the
``backend`` directory derived from this file's location.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

# .../backend/app/analysis/sast/config.py -> parents[3] == .../backend
BACKEND_DIR = Path(__file__).resolve().parents[3]

DEFAULT_SEMGREP_BIN = "semgrep"
DEFAULT_TOOL_TIMEOUT_SECONDS = 45.0
DEFAULT_MAX_FINDINGS = 200


@dataclass(frozen=True)
class SastSettings:
    semgrep_bin: str
    semgrep_rules_dir: Path
    explanations_dir: Path
    tool_timeout_seconds: float
    max_findings: int


def _env_text(name: str, default: str) -> str:
    value = os.environ.get(name)
    if value is None:
        return default
    value = value.strip()
    return value or default


def _env_float(name: str, default: float, *, minimum: float) -> float:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = float(raw.strip())
    except ValueError:
        return default
    if value < minimum:
        return default
    return value


def _env_int(name: str, default: int, *, minimum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError:
        return default
    if value < minimum:
        return default
    return value


def _resolve_dir(raw: str, default: Path) -> Path:
    path = Path(raw).expanduser()
    if not path.is_absolute():
        path = BACKEND_DIR / path
    return path


def load_settings() -> SastSettings:
    """Read SAST settings from the process environment.

    Recognised variables: ``SEMGREP_BIN``, ``SEMGREP_RULES_DIR``,
    ``EXPLANATIONS_DIR``, ``TOOL_TIMEOUT_SECONDS`` and ``MAX_FINDINGS``.
    Invalid numeric values fall back to the documented defaults.
    """

    rules_raw = _env_text("SEMGREP_RULES_DIR", "rules/semgrep")
    explanations_raw = _env_text("EXPLANATIONS_DIR", "rules/explanations")
    return SastSettings(
        semgrep_bin=_env_text("SEMGREP_BIN", DEFAULT_SEMGREP_BIN),
        semgrep_rules_dir=_resolve_dir(rules_raw, BACKEND_DIR / "rules" / "semgrep"),
        explanations_dir=_resolve_dir(
            explanations_raw, BACKEND_DIR / "rules" / "explanations"
        ),
        tool_timeout_seconds=_env_float(
            "TOOL_TIMEOUT_SECONDS", DEFAULT_TOOL_TIMEOUT_SECONDS, minimum=0.001
        ),
        max_findings=_env_int("MAX_FINDINGS", DEFAULT_MAX_FINDINGS, minimum=0),
    )


__all__ = ["BACKEND_DIR", "SastSettings", "load_settings"]
