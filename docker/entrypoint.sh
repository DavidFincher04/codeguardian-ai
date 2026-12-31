#!/bin/sh
# CodeGuardian AI container entrypoint.
#
# 1. Wait (bounded retries) for PostgreSQL to accept connections.
# 2. Run `alembic upgrade head` once per container start (idempotent).
# 3. exec a single Uvicorn process on ${PORT:-7860} (no reload, no workers).
#
# Optional arguments override the default Uvicorn command after migrations,
# which makes one-off container tasks (for example a shell) possible:
#   docker compose run --rm app sh
set -eu

BACKEND_DIR="${BACKEND_DIR:-/app/backend}"
WAIT_FOR_DB_SCRIPT="${WAIT_FOR_DB_SCRIPT:-/app/docker/wait_for_db.py}"
PORT="${PORT:-7860}"

cd "$BACKEND_DIR"

echo "[entrypoint] waiting for database (bounded retries)..."
if ! python "$WAIT_FOR_DB_SCRIPT"; then
    echo "[entrypoint] ERROR: database did not become ready; aborting start" >&2
    exit 1
fi

echo "[entrypoint] running database migrations: alembic upgrade head"
if ! alembic upgrade head; then
    echo "[entrypoint] ERROR: alembic upgrade head failed; aborting start" >&2
    exit 1
fi
echo "[entrypoint] migrations complete"

if [ "$#" -gt 0 ]; then
    exec "$@"
fi

echo "[entrypoint] starting uvicorn on 0.0.0.0:${PORT} (single process, no reload)"
# Keep numerical libraries single-threaded on small CPU/memory instances.
export OMP_NUM_THREADS="${OMP_NUM_THREADS:-1}"
export MKL_NUM_THREADS="${MKL_NUM_THREADS:-1}"
export OPENBLAS_NUM_THREADS="${OPENBLAS_NUM_THREADS:-1}"
export NUMEXPR_NUM_THREADS="${NUMEXPR_NUM_THREADS:-1}"
exec uvicorn app.main:app --host 0.0.0.0 --port "$PORT"
