"""Settings defaults, path resolution and production cookie forcing."""

from __future__ import annotations

from app.core.config import (
    BACKEND_DIR,
    DEFAULT_DATABASE_URL,
    Settings,
    get_settings,
    settings,
)

_ENV_KEYS = (
    "ENV",
    "DATABASE_URL",
    "JWT_SECRET",
    "COOKIE_SECURE",
    "SESSION_TTL_HOURS",
    "RATE_LIMIT_ENABLED",
    "LOG_LEVEL",
    "FRONTEND_DIST_DIR",
    "MODEL_ARTIFACT_DIR",
    "SEMGREP_RULES_DIR",
    "EXPLANATIONS_DIR",
    "SEMGREP_BIN",
    "MAX_TOTAL_BYTES",
    "MAX_FILES",
    "MAX_FINDINGS",
    "MAX_CAG_FUNCTIONS",
    "TOOL_TIMEOUT_SECONDS",
    "ENGINE_VERSION",
    "DEMO_USER_EMAIL",
    "DEMO_USER_PASSWORD",
    "TEST_DATABASE_URL",
)


def test_settings_defaults_and_relative_path_resolution(monkeypatch) -> None:
    for key in _ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    current = Settings(_env_file=None)

    assert current.env == "development"
    assert current.database_url == DEFAULT_DATABASE_URL
    assert current.jwt_secret == "dev-change-me"
    assert current.cookie_secure is False
    assert current.session_ttl_hours == 168
    assert current.rate_limit_enabled is True
    assert current.log_level == "INFO"
    assert current.semgrep_bin == "semgrep"
    assert current.max_total_bytes == 1_048_576
    assert current.max_files == 20
    assert current.max_findings == 200
    assert current.max_cag_functions == 30
    assert current.tool_timeout_seconds == 45
    assert current.engine_version == "0.1.0"
    assert current.demo_user_email is None
    assert current.demo_user_password is None
    assert current.test_database_url is None

    assert current.frontend_dist_dir == (BACKEND_DIR / "../frontend/dist").resolve()
    assert current.model_artifact_dir == (
        BACKEND_DIR / "../ml/artifacts/cag-gnn-v1"
    ).resolve()
    assert current.semgrep_rules_dir == (BACKEND_DIR / "./rules/semgrep").resolve()
    assert current.explanations_dir == (BACKEND_DIR / "./rules/explanations").resolve()


def test_settings_reads_environment_and_resolves_custom_relative_paths(
    monkeypatch,
) -> None:
    monkeypatch.setenv("JWT_SECRET", "env-secret")
    monkeypatch.setenv("FRONTEND_DIST_DIR", "custom-dist")
    monkeypatch.setenv("MAX_FILES", "7")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql+psycopg://u:p@db/test_db")
    current = Settings(_env_file=None)
    assert current.jwt_secret == "env-secret"
    assert current.frontend_dist_dir == (BACKEND_DIR / "custom-dist").resolve()
    assert current.max_files == 7
    assert current.test_database_url == "postgresql+psycopg://u:p@db/test_db"


def test_production_forces_secure_cookie_even_when_env_says_false(monkeypatch) -> None:
    monkeypatch.setenv("ENV", "production")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    production = Settings(_env_file=None)
    assert production.env == "production"
    assert production.cookie_secure is True

    explicit = Settings(_env_file=None, env="production", cookie_secure=False)
    assert explicit.cookie_secure is True

    development = Settings(_env_file=None, env="development", cookie_secure=False)
    assert development.cookie_secure is False


def test_get_settings_is_cached_and_matches_module_singleton() -> None:
    assert get_settings() is settings
    assert get_settings() is get_settings()
