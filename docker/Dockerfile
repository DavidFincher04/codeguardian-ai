# syntax=docker/dockerfile:1
#
# CodeGuardian AI single-container image.
# Build from the repository root:
#   docker build -f docker/Dockerfile .
#
# Stage 1 builds the React/Vite frontend with Node 20.
# Stage 2 is a Python 3.12-slim runtime with CPU-only PyTorch, the SAST tools,
# the built frontend, fixtures and the optional ML artifact. It runs as a
# non-root user and starts through docker/entrypoint.sh (one Uvicorn process).

# ---------------------------------------------------------------------------
# Stage 1: frontend build
# ---------------------------------------------------------------------------
FROM node:20-bookworm-slim AS frontend-build

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
# The frontend imports shared JSON fixtures from the repository root
# (`/app/fixtures`), so make them available to the TypeScript build.
COPY fixtures/ /app/fixtures/
RUN npm run build

# ---------------------------------------------------------------------------
# Stage 1b: collect the optional ML artifact
#
# `ml/` is owned by W6 and may not exist on a clean checkout yet. Copying the
# filtered build context into this throwaway stage lets us collect
# `ml/artifacts/**` when present without failing the build when it is absent.
# Raw/processed datasets are excluded by .dockerignore.
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS artifact-prep

WORKDIR /ctx
COPY . /ctx
RUN mkdir -p /out/ml/artifacts \
    && if [ -d /ctx/ml/artifacts ]; then cp -a /ctx/ml/artifacts/. /out/ml/artifacts/; fi

# ---------------------------------------------------------------------------
# Stage 2: runtime
# ---------------------------------------------------------------------------
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ENV=production \
    PORT=7860 \
    COOKIE_SECURE=true \
    FRONTEND_DIST_DIR=/app/frontend/dist \
    MODEL_ARTIFACT_DIR=/app/ml/artifacts/cag-gnn-v1 \
    SEMGREP_RULES_DIR=/app/backend/rules/semgrep \
    EXPLANATIONS_DIR=/app/backend/rules/explanations \
    SEMGREP_BIN=semgrep

# Runtime libraries only: CA certificates for TLS (Neon) and libgomp for
# CPU PyTorch. No compilers or Node.js in the runtime stage.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Non-root runtime user (UID 1000 matches common container/Space defaults).
RUN useradd --create-home --uid 1000 --shell /usr/sbin/nologin appuser

WORKDIR /app

# Backend source, pyproject and tool requirements. Copying the backend before
# installing lets pip install the project and its dependencies from pyproject.
COPY backend/ /app/backend/
COPY docker/ /app/docker/
COPY fixtures/ /app/fixtures/
RUN chmod +x /app/docker/entrypoint.sh

# Install CPU-only PyTorch first from the official CPU wheel index, then the
# backend (whose torch>=2.5,<3.0 requirement is already satisfied by the CPU
# wheel, so the CUDA wheel is never pulled), then Bandit + Semgrep.
RUN python -m pip install --no-cache-dir --upgrade pip setuptools wheel \
    && python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu \
        "torch>=2.5,<3.0" \
    && python -m pip install --no-cache-dir /app/backend \
    && python -m pip install --no-cache-dir -r /app/backend/requirements-tools.txt

# Built frontend SPA and the optional ML artifact collected in stage 1b.
COPY --from=frontend-build /app/frontend/dist /app/frontend/dist
COPY --from=artifact-prep /out/ml /app/ml

# App files stay root-owned and read-only for the runtime user (the app only
# reads the SPA and model artifact); temp files go to /tmp.

WORKDIR /app/backend
USER appuser

EXPOSE 7860

# The entrypoint waits for PostgreSQL, runs `alembic upgrade head`, then execs
# a single Uvicorn process on ${PORT:-7860} (no dev server, no autoreload).
ENTRYPOINT ["/app/docker/entrypoint.sh"]
