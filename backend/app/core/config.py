"""Application settings (W0 placeholder; owner W2 replaces/augments).

Reads the frozen environment variable names from ``docs/workstreams.md`` §2.6
using pydantic-settings. Relative path defaults resolve against the ``backend/``
directory so the app behaves the same from any working directory.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian"
)


class Settings(BaseSettings):
    """Typed application settings with safe development defaults."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env", "backend/.env"),
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    env: Literal["development", "test", "production"] = "development"
    database_url: str = DEFAULT_DATABASE_URL
    jwt_secret: str = "dev-change-me"
    cookie_secure: bool = False
    session_ttl_hours: int = 168
    rate_limit_enabled: bool = True
    log_level: str = "INFO"

    # Relative defaults resolve against backend/ (see validator below).
    frontend_dist_dir: Path = Path("../frontend/dist")
    model_artifact_dir: Path = Path("../ml/artifacts/cag-gnn-v1")
    semgrep_rules_dir: Path = Path("./rules/semgrep")
    explanations_dir: Path = Path("./rules/explanations")
    semgrep_bin: str = "semgrep"

    max_total_bytes: int = 1048576
    max_files: int = 20
    max_findings: int = 200
    max_cag_functions: int = 30
    tool_timeout_seconds: int = 45
    engine_version: str = "0.1.0"

    # Used only by backend/scripts/seed_demo.py (owner W2).
    demo_user_email: str | None = None
    demo_user_password: str | None = None

    @field_validator(
        "frontend_dist_dir",
        "model_artifact_dir",
        "semgrep_rules_dir",
        "explanations_dir",
        mode="after",
    )
    @classmethod
    def _resolve_against_backend(cls, value: Path) -> Path:
        if value.is_absolute():
            return value
        return (BACKEND_DIR / value).resolve()


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()


settings = get_settings()

__all__ = ["BACKEND_DIR", "DEFAULT_DATABASE_URL", "Settings", "get_settings", "settings"]
