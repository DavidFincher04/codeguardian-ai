#!/usr/bin/env python3
"""Wait for PostgreSQL with bounded retries before starting the app.

Standalone helper used by ``docker/entrypoint.sh``. It deliberately does not
import the application settings so it can run before migrations and without
any optional dependencies beyond SQLAlchemy/psycopg.

Environment variables:
    DATABASE_URL                 SQLAlchemy URL (default: dev URL from .env.example)
    DB_WAIT_MAX_ATTEMPTS         positive integer, default 30
    DB_WAIT_DELAY_SECONDS        non-negative float, default 2.0
    DB_WAIT_CONNECT_TIMEOUT      positive float used for PostgreSQL connect timeout,
                                 default 5.0

Exit code 0 when the database answered ``SELECT 1``; exit code 1 after the
bounded retries are exhausted. Passwords are never printed in logs.
"""

from __future__ import annotations

import os
import re
import sys
import time
from collections.abc import Callable, Mapping
from typing import Any

DEFAULT_DATABASE_URL = (
    "postgresql+psycopg://codeguardian:codeguardian@localhost:5432/codeguardian"
)
DEFAULT_MAX_ATTEMPTS = 30
DEFAULT_DELAY_SECONDS = 2.0
DEFAULT_CONNECT_TIMEOUT = 5.0

_SECRET_PATTERN = re.compile(r"(://[^:/@\s]+:)([^@\s]+)(@)")


class DatabaseWaitTimeout(RuntimeError):
    """Raised when the database is not ready after the bounded retries."""


def redact_database_url(database_url: str) -> str:
    """Return the URL with any password replaced by ``***`` for safe logging."""
    try:
        from sqlalchemy.engine import make_url

        return make_url(database_url).render_as_string(hide_password=True)
    except Exception:
        return _SECRET_PATTERN.sub(r"\1***\3", database_url)


def check_database(database_url: str, connect_timeout: float = DEFAULT_CONNECT_TIMEOUT) -> None:
    """Open a connection and run ``SELECT 1``. Raises on any failure."""
    from sqlalchemy import create_engine, text

    kwargs: dict[str, Any] = {}
    if database_url.startswith("postgresql"):
        kwargs["connect_args"] = {"connect_timeout": max(1, int(connect_timeout))}

    engine = create_engine(database_url, pool_pre_ping=True, future=True, **kwargs)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    finally:
        engine.dispose()


def wait_for_database(
    database_url: str,
    *,
    max_attempts: int = DEFAULT_MAX_ATTEMPTS,
    delay_seconds: float = DEFAULT_DELAY_SECONDS,
    check: Callable[[str], Any] = check_database,
    sleep: Callable[[float], Any] = time.sleep,
    log: Callable[[str], Any] = print,
) -> int:
    """Wait until ``check`` succeeds, up to ``max_attempts`` attempts.

    Returns the number of attempts used. Raises ``ValueError`` for invalid
    retry settings and ``DatabaseWaitTimeout`` when every attempt fails.
    """
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")
    if delay_seconds < 0:
        raise ValueError("delay_seconds must be >= 0")

    target = redact_database_url(database_url)
    last_error_name = "unknown"
    for attempt in range(1, max_attempts + 1):
        try:
            check(database_url)
        except Exception as exc:  # noqa: BLE001 - report a safe class name only
            last_error_name = type(exc).__name__
            log(
                f"[wait_for_db] attempt {attempt}/{max_attempts} failed "
                f"({last_error_name}) for {target}"
            )
            if attempt < max_attempts:
                sleep(delay_seconds)
            continue

        log(f"[wait_for_db] database ready after {attempt} attempt(s) ({target})")
        return attempt

    raise DatabaseWaitTimeout(
        f"database not ready after {max_attempts} attempts ({last_error_name})"
    )


def _read_env(env: Mapping[str, str]) -> tuple[str, int, float, float]:
    database_url = env.get("DATABASE_URL") or DEFAULT_DATABASE_URL

    def positive_int(name: str, default: int) -> int:
        raw = env.get(name)
        if raw is None or not raw.strip():
            return default
        try:
            value = int(raw)
        except ValueError:
            print(
                f"[wait_for_db] ignoring invalid {name}={raw!r}; using {default}",
                file=sys.stderr,
            )
            return default
        if value < 1:
            print(
                f"[wait_for_db] ignoring out-of-range {name}={raw!r}; using {default}",
                file=sys.stderr,
            )
            return default
        return value

    def non_negative_float(name: str, default: float) -> float:
        raw = env.get(name)
        if raw is None or not raw.strip():
            return default
        try:
            value = float(raw)
        except ValueError:
            print(
                f"[wait_for_db] ignoring invalid {name}={raw!r}; using {default}",
                file=sys.stderr,
            )
            return default
        if value < 0:
            print(
                f"[wait_for_db] ignoring out-of-range {name}={raw!r}; using {default}",
                file=sys.stderr,
            )
            return default
        return value

    def positive_float(name: str, default: float) -> float:
        value = non_negative_float(name, default)
        return value if value > 0 else default

    max_attempts = positive_int("DB_WAIT_MAX_ATTEMPTS", DEFAULT_MAX_ATTEMPTS)
    delay_seconds = non_negative_float("DB_WAIT_DELAY_SECONDS", DEFAULT_DELAY_SECONDS)
    connect_timeout = positive_float("DB_WAIT_CONNECT_TIMEOUT", DEFAULT_CONNECT_TIMEOUT)
    return database_url, max_attempts, delay_seconds, connect_timeout


def main(
    env: Mapping[str, str] | None = None,
    *,
    check: Callable[[str], Any] | None = None,
    sleep: Callable[[float], Any] = time.sleep,
    log: Callable[[str], Any] = print,
) -> int:
    """CLI entry point. Returns 0 when ready, 1 after exhausted retries."""
    source_env = os.environ if env is None else env
    database_url, max_attempts, delay_seconds, connect_timeout = _read_env(source_env)

    def default_check(url: str) -> None:
        check_database(url, connect_timeout=connect_timeout)

    active_check = default_check if check is None else check
    try:
        wait_for_database(
            database_url,
            max_attempts=max_attempts,
            delay_seconds=delay_seconds,
            check=active_check,
            sleep=sleep,
            log=log,
        )
    except DatabaseWaitTimeout as exc:
        print(
            f"[wait_for_db] ERROR: {exc}; target={redact_database_url(database_url)}",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        print("[wait_for_db] interrupted", file=sys.stderr)
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
