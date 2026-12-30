"""Static tests for W1 Docker/compose/entrypoint assets."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_dockerfile_is_multi_stage_with_node_build_and_slim_python_runtime() -> None:
    dockerfile = _read("docker/Dockerfile")

    assert re.search(r"(?mi)^FROM\s+node:20", dockerfile)
    assert "npm ci" in dockerfile
    assert "npm run build" in dockerfile
    assert re.search(r"(?mi)^FROM\s+python:3\.12-slim", dockerfile)
    assert "https://download.pytorch.org/whl/cpu" in dockerfile
    assert "requirements-tools.txt" in dockerfile
    assert "fixtures/" in dockerfile
    assert "docker/entrypoint.sh" in dockerfile
    assert "COPY --from=frontend-build /app/frontend/dist /app/frontend/dist" in dockerfile
    assert "EXPOSE 7860" in dockerfile
    assert "PORT=7860" in dockerfile
    assert re.search(r"(?mi)^USER\s+(?!root\b)\S+", dockerfile)
    assert "ENTRYPOINT [\"/app/docker/entrypoint.sh\"]" in dockerfile
    # The runtime user must not own (and so cannot modify) the built SPA or the
    # model artifact; the app only reads them.
    assert "chown -R appuser" not in dockerfile
    # No dev server or autoreload in the image definition.
    assert "--reload" not in dockerfile
    assert "npm run dev" not in dockerfile
    assert "--workers" not in dockerfile


def test_entrypoint_waits_runs_migrations_and_execs_single_uvicorn() -> None:
    entrypoint = _read("docker/entrypoint.sh")

    assert entrypoint.startswith("#!/bin/sh")
    assert "set -eu" in entrypoint
    assert "wait_for_db.py" in entrypoint
    assert "alembic upgrade head" in entrypoint
    assert "exec uvicorn app.main:app --host 0.0.0.0 --port \"$PORT\"" in entrypoint
    assert "PORT=\"${PORT:-7860}\"" in entrypoint
    assert "--reload" not in entrypoint
    assert "--workers" not in entrypoint
    # Both the wait failure and the migration failure must abort non-zero.
    assert entrypoint.count("exit 1") >= 2
    assert "ERROR: database did not become ready" in entrypoint
    assert "ERROR: alembic upgrade head failed" in entrypoint


def test_compose_defines_postgres_with_healthcheck_and_app_service() -> None:
    compose = yaml.safe_load(_read("docker-compose.yml"))

    assert compose["services"]["db"]["image"] == "postgres:16"
    db_healthcheck = compose["services"]["db"]["healthcheck"]
    assert "pg_isready" in " ".join(db_healthcheck["test"])
    assert any("codeguardian_pgdata" in str(volume) for volume in compose["services"]["db"]["volumes"])
    assert "codeguardian_pgdata" in compose["volumes"]

    app = compose["services"]["app"]
    assert app["build"]["context"] == "."
    assert app["build"]["dockerfile"] == "docker/Dockerfile"
    assert "7860:7860" in app["ports"]
    assert app["environment"]["ENV"] == "development"
    assert app["environment"]["DATABASE_URL"].startswith(
        "postgresql+psycopg://codeguardian:codeguardian@db:5432/codeguardian"
    )
    assert "JWT_SECRET" in app["environment"]
    assert app["depends_on"]["db"]["condition"] == "service_healthy"


def test_dockerignore_excludes_secrets_caches_docs_and_raw_data_but_keeps_artifacts() -> None:
    lines = [
        line.strip()
        for line in _read(".dockerignore").splitlines()
        if line.strip() and not line.strip().startswith("#")
    ]

    for required in (
        ".git",
        "docs",
        ".env",
        ".env.*",
        "**/__pycache__",
        "**/.venv",
        "**/node_modules",
        "**/.pytest_cache",
        "ml/data/raw",
        "ml/data/processed",
    ):
        assert required in lines, f"missing {required} in .dockerignore"
    assert "!ml/artifacts/**/*.pt" in lines
    # The whole ml directory must not be excluded (the artifact is copied when present).
    assert "ml" not in lines
    assert "ml/" not in lines
