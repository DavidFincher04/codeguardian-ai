"""FastAPI application factory (owner W2).

Builds the production app: lifespan worker hooks, request-id + security-header
middleware, the frozen error envelope, every API router under ``/api/v1`` and
SPA serving from ``FRONTEND_DIST_DIR``. Unknown ``/api/*`` paths always return
the JSON error envelope and never fall back to SPA HTML.
"""

from __future__ import annotations

import logging
import mimetypes
import re
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from starlette.datastructures import Headers, MutableHeaders, QueryParams
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import analytics, auth, findings, functions, health, meta, reports, scans
from app.core.config import settings
from app.core.errors import (
    AppError,
    app_error_handler,
    error_envelope,
    error_response,
    http_exception_handler as base_http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.core.logging import (
    configure_logging,
    new_request_id,
    reset_request_id,
    set_request_id,
)
from app.core.security import apply_security_headers

# Kept for W0 smoke-test imports; the remaining W0 placeholder routers still
# use these codes (auth/scans-meta placeholders are replaced workstream by
# workstream).
PLACEHOLDER_CODE = "NOT_IMPLEMENTED"
PLACEHOLDER_MESSAGE = "Not implemented yet"

logger = logging.getLogger("app.main")

_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_REPORT_HTML_PATH_RE = re.compile(r"^/api/v1/scans/[^/]+/report$")

_MEDIA_TYPES: dict[str, str] = {
    ".html": "text/html; charset=utf-8",
    ".htm": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".map": "application/json",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".ico": "image/x-icon",
    ".webp": "image/webp",
    ".woff": "font/woff",
    ".woff2": "font/woff2",
    ".ttf": "font/ttf",
    ".txt": "text/plain; charset=utf-8",
    ".wasm": "application/wasm",
}


def _sanitize_request_id(value: str | None) -> str | None:
    if value and _REQUEST_ID_RE.match(value):
        return value
    return None


class RequestContextMiddleware:
    """Attach request id + security headers to every HTTP response."""

    def __init__(self, app: object) -> None:
        self.app = app

    async def __call__(self, scope: dict, receive: object, send: object) -> None:
        if scope.get("type") != "http":
            await self.app(scope, receive, send)  # type: ignore[operator]
            return

        headers = Headers(scope=scope)
        request_id = _sanitize_request_id(headers.get("x-request-id")) or new_request_id()
        scope.setdefault("state", {})["request_id"] = request_id
        token = set_request_id(request_id)
        status_code = 500
        started = time.perf_counter()
        path = scope.get("path", "")
        # Only the successful printable HTML report may be framed, and only by
        # the same origin (the SPA's hidden print iframe).
        is_report_html_request = (
            scope.get("method") in ("GET", "HEAD")
            and isinstance(path, str)
            and _REPORT_HTML_PATH_RE.match(path) is not None
            and QueryParams(scope.get("query_string", b"")).get("format") == "html"
        )

        async def send_with_headers(message: dict) -> None:
            nonlocal status_code
            if message.get("type") == "http.response.start":
                status_code = int(message.get("status", 500))
                response_headers = MutableHeaders(scope=message)
                apply_security_headers(
                    response_headers,
                    allow_same_origin_framing=(
                        is_report_html_request and status_code == 200
                    ),
                )
                response_headers["X-Request-ID"] = request_id
            await send(message)  # type: ignore[operator]

        try:
            await self.app(scope, receive, send_with_headers)  # type: ignore[operator]
        finally:
            duration_ms = (time.perf_counter() - started) * 1000.0
            logger.info(
                "request_id=%s method=%s path=%s status=%s duration_ms=%.1f",
                request_id,
                scope.get("method", "-"),
                scope.get("path", "-"),
                status_code,
                duration_ms,
            )
            reset_request_id(token)


def _is_api_path(path: str) -> bool:
    return path == "/api" or path.startswith("/api/")


def _resolve_dist_file(dist: Path, relative: str) -> Path | None:
    """Resolve a path inside ``dist`` or return ``None`` (traversal-safe)."""
    try:
        root = dist.resolve()
        candidate = (root / relative).resolve()
        candidate.relative_to(root)
    except (OSError, ValueError):
        return None
    return candidate if candidate.is_file() else None


def _file_response(path: Path, dist: Path) -> FileResponse:
    suffix = path.suffix.lower()
    media_type = _MEDIA_TYPES.get(suffix) or mimetypes.guess_type(path.name)[0]
    if not media_type:
        media_type = "application/octet-stream"
    try:
        relative = path.resolve().relative_to(dist.resolve()).as_posix()
    except ValueError:
        relative = path.name
    if path.name == "index.html":
        cache_control = "no-cache"
    elif relative.startswith("assets/"):
        cache_control = "public, max-age=31536000, immutable"
    else:
        cache_control = "public, max-age=3600"
    return FileResponse(
        path,
        media_type=media_type,
        headers={"Cache-Control": cache_control},
    )


def _spa_response(path: str) -> Response | None:
    """Return the SPA file/index response or a JSON hint when dist is missing."""
    dist = Path(settings.frontend_dist_dir)
    index = dist / "index.html"
    if not index.is_file():
        if path in ("", "/"):
            return JSONResponse(
                status_code=200,
                content={
                    "message": "Frontend build not found. Run `npm run build` in frontend/.",
                    "api": "/api/v1",
                },
            )
        return None

    relative = path.lstrip("/")
    if relative:
        candidate = _resolve_dist_file(dist, relative)
        if candidate is not None:
            return _file_response(candidate, dist)
    return _file_response(index, dist)


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> Response:
    """Use the SPA fallback for non-API GET 404s; everything else is JSON."""
    if exc.status_code == 404 and request.method == "GET":
        path = request.url.path
        if not _is_api_path(path):
            response = _spa_response(path)
            if response is not None:
                return response
    return await base_http_exception_handler(request, exc)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    del application
    configure_logging()
    logger.info(
        "startup env=%s log_level=%s rate_limit_enabled=%s cookie_secure=%s",
        settings.env,
        settings.log_level,
        settings.rate_limit_enabled,
        settings.cookie_secure,
    )

    worker_module = None
    try:
        # Imported lazily so a worker-module failure cannot block API startup.
        from app.worker import worker as worker_module  # type: ignore[no-redef]

        stale = worker_module.mark_stale_scans_failed()
        worker_module.start_worker()
        logger.info("worker_started stale_marked_failed=%s", stale)
    except Exception:
        logger.exception("worker_startup_failed api_continues_without_worker")

    try:
        yield
    finally:
        if worker_module is not None:
            try:
                worker_module.stop_worker()
                logger.info("worker_stopped")
            except Exception:
                logger.exception("worker_shutdown_failed")


def create_app() -> FastAPI:
    """Create the FastAPI application."""
    configure_logging()
    application = FastAPI(
        title="CodeGuardian AI API",
        version=settings.engine_version,
        description="CodeGuardian AI backend API. Contracts: docs/contracts/.",
        lifespan=lifespan,
    )

    application.add_middleware(RequestContextMiddleware)

    application.add_exception_handler(AppError, app_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_exception_handler)
    application.add_exception_handler(HTTPException, http_exception_handler)
    application.add_exception_handler(RequestValidationError, validation_exception_handler)
    application.add_exception_handler(Exception, unhandled_exception_handler)

    prefix = "/api/v1"
    for module in (health, auth, scans, findings, functions, reports, analytics, meta):
        application.include_router(module.router, prefix=prefix)

    return application


app = create_app()

__all__ = [
    "PLACEHOLDER_CODE",
    "PLACEHOLDER_MESSAGE",
    "app",
    "create_app",
    "error_envelope",
]
