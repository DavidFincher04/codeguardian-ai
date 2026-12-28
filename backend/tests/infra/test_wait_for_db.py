"""Tests for docker/wait_for_db.py (bounded DB wait + safe logging)."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
WAIT_FOR_DB_PATH = REPO_ROOT / "docker" / "wait_for_db.py"


def load_wait_for_db() -> ModuleType:
    spec = importlib.util.spec_from_file_location("wait_for_db_under_test", WAIT_FOR_DB_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wait_for_db = load_wait_for_db()


def test_wait_for_database_succeeds_on_first_attempt() -> None:
    calls: list[str] = []
    sleeps: list[float] = []
    logs: list[str] = []

    attempts = wait_for_db.wait_for_database(
        "postgresql+psycopg://user:secret@db:5432/codeguardian",
        max_attempts=3,
        delay_seconds=0.5,
        check=lambda url: calls.append(url),
        sleep=sleeps.append,
        log=logs.append,
    )

    assert attempts == 1
    assert len(calls) == 1
    assert sleeps == []
    assert logs and "database ready after 1 attempt(s)" in logs[0]
    assert "secret" not in logs[0]


def test_wait_for_database_retries_then_succeeds() -> None:
    attempts_made = 0
    sleeps: list[float] = []
    logs: list[str] = []

    def flaky_check(_url: str) -> None:
        nonlocal attempts_made
        attempts_made += 1
        if attempts_made < 3:
            raise ConnectionError("not ready")

    attempts = wait_for_db.wait_for_database(
        "postgresql+psycopg://user:secret@db:5432/codeguardian",
        max_attempts=5,
        delay_seconds=0.25,
        check=flaky_check,
        sleep=sleeps.append,
        log=logs.append,
    )

    assert attempts == 3
    assert sleeps == [0.25, 0.25]
    assert any("attempt 1/5 failed (ConnectionError)" in line for line in logs)
    assert any("attempt 2/5 failed (ConnectionError)" in line for line in logs)
    assert any("database ready after 3 attempt(s)" in line for line in logs)
    assert all("secret" not in line for line in logs)


def test_wait_for_database_exhausts_bounded_retries_and_raises() -> None:
    sleeps: list[float] = []
    logs: list[str] = []

    def always_fail(_url: str) -> None:
        raise TimeoutError("still down")

    with pytest.raises(wait_for_db.DatabaseWaitTimeout) as excinfo:
        wait_for_db.wait_for_database(
            "postgresql+psycopg://user:secret@db:5432/codeguardian",
            max_attempts=3,
            delay_seconds=1.5,
            check=always_fail,
            sleep=sleeps.append,
            log=logs.append,
        )

    assert "3 attempts" in str(excinfo.value)
    assert "TimeoutError" in str(excinfo.value)
    assert sleeps == [1.5, 1.5]
    assert len([line for line in logs if "failed" in line]) == 3


@pytest.mark.parametrize(
    ("max_attempts", "delay_seconds"),
    [(0, 1.0), (-1, 1.0), (1, -0.5)],
)
def test_wait_for_database_rejects_invalid_settings(
    max_attempts: int, delay_seconds: float
) -> None:
    with pytest.raises(ValueError):
        wait_for_db.wait_for_database(
            "postgresql+psycopg://user:pass@db:5432/codeguardian",
            max_attempts=max_attempts,
            delay_seconds=delay_seconds,
            check=lambda _url: None,
        )


def test_redact_database_url_hides_password_and_keeps_query() -> None:
    redacted = wait_for_db.redact_database_url(
        "postgresql+psycopg://codeguardian:s3cret-pass@ep-example.neon.tech:5432/codeguardian?sslmode=require"
    )

    assert "s3cret-pass" not in redacted
    assert "***" in redacted
    assert "ep-example.neon.tech:5432/codeguardian" in redacted
    assert "sslmode=require" in redacted


def test_redact_database_url_falls_back_for_malformed_urls() -> None:
    redacted = wait_for_db.redact_database_url("not a url with ://user:topsecret@host")
    assert "topsecret" not in redacted


def test_main_returns_0_on_success_and_logs_safely(capsys: pytest.CaptureFixture[str]) -> None:
    env = {
        "DATABASE_URL": "postgresql+psycopg://user:secret@db:5432/codeguardian",
        "DB_WAIT_MAX_ATTEMPTS": "2",
        "DB_WAIT_DELAY_SECONDS": "0",
    }
    calls: list[str] = []

    code = wait_for_db.main(
        env,
        check=lambda url: calls.append(url),
        sleep=lambda _seconds: None,
        log=lambda message: print(message),
    )

    captured = capsys.readouterr()
    assert code == 0
    assert len(calls) == 1
    assert "database ready after 1 attempt(s)" in captured.out
    assert "secret" not in captured.out
    assert "secret" not in captured.err


def test_main_returns_1_after_timeout_with_clear_error(
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = {
        "DATABASE_URL": "postgresql+psycopg://user:secret@db:5432/codeguardian",
        "DB_WAIT_MAX_ATTEMPTS": "2",
        "DB_WAIT_DELAY_SECONDS": "0",
    }
    sleeps: list[float] = []

    def failing_check(_url: str) -> None:
        raise ConnectionError("refused")

    code = wait_for_db.main(
        env,
        check=failing_check,
        sleep=sleeps.append,
        log=lambda _message: None,
    )

    captured = capsys.readouterr()
    assert code == 1
    assert sleeps == [0.0]
    assert "ERROR: database not ready after 2 attempts" in captured.err
    assert "secret" not in captured.err


def test_main_ignores_invalid_retry_env_values(
    capsys: pytest.CaptureFixture[str],
) -> None:
    env = {
        "DATABASE_URL": "postgresql+psycopg://user:pass@db:5432/codeguardian",
        "DB_WAIT_MAX_ATTEMPTS": "not-a-number",
        "DB_WAIT_DELAY_SECONDS": "-5",
    }
    sleeps: list[float] = []
    seen_attempts = 0

    def flaky_check(_url: str) -> None:
        nonlocal seen_attempts
        seen_attempts += 1
        if seen_attempts < 2:
            raise ConnectionError("not yet")

    code = wait_for_db.main(
        env,
        check=flaky_check,
        sleep=sleeps.append,
        log=lambda _message: None,
    )

    captured = capsys.readouterr()
    assert code == 0
    assert sleeps == [wait_for_db.DEFAULT_DELAY_SECONDS]
    assert "ignoring invalid DB_WAIT_MAX_ATTEMPTS" in captured.err
    assert "ignoring out-of-range DB_WAIT_DELAY_SECONDS" in captured.err
