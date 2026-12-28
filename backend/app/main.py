"""FastAPI application factory (W0 placeholder; owner W2 replaces it).

W0 mounts every placeholder router under ``/api/v1`` and installs error handlers
that always produce the standard error envelope from ``docs/workstreams.md`` §2.2.
The W0 stub does not serve the built frontend; W2 adds the SPA static mount.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.v1 import analytics, auth, findings, functions, health, meta, reports, scans

PLACEHOLDER_CODE = "NOT_IMPLEMENTED"
PLACEHOLDER_MESSAGE = "Not implemented yet"

_HTTP_CODES: dict[int, str] = {
    400: "VALIDATION_ERROR",
    401: "UNAUTHENTICATED",
    403: "FORBIDDEN",
    404: "NOT_FOUND",
    405: "VALIDATION_ERROR",
    409: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    422: "VALIDATION_ERROR",
    429: "RATE_LIMITED",
    500: "INTERNAL_ERROR",
}

_DEFAULT_MESSAGES: dict[int, str] = {
    400: "Bad request",
    401: "Authentication required",
    403: "Forbidden",
    404: "Not found",
    405: "Method not allowed",
    409: "Conflict",
    413: "Payload too large",
    422: "Validation error",
    429: "Too many requests",
    500: "Internal server error",
}


def error_envelope(code: str, message: str, details: Any = None) -> dict[str, Any]:
    """Build the §2.2 error envelope ``{"error": {code, message, details}}``."""
    return {"error": {"code": code, "message": message, "details": details}}


def _error_response(
    status_code: int, code: str, message: str, details: Any = None
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(error_envelope(code, message, details)),
    )


def _http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    del request
    status_code = exc.status_code
    default_code = _HTTP_CODES.get(status_code)
    if default_code is None:
        default_code = "INTERNAL_ERROR" if status_code >= 500 else "VALIDATION_ERROR"
    default_message = _DEFAULT_MESSAGES.get(status_code, "Request failed")

    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        return _error_response(
            status_code,
            str(detail["code"]),
            str(detail["message"]),
            detail.get("details"),
        )
    if isinstance(detail, str) and detail:
        message = detail
    else:
        message = default_message
    return _error_response(status_code, default_code, message, None)


def _validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    del request
    return _error_response(
        422,
        "VALIDATION_ERROR",
        "Request validation failed",
        {"errors": jsonable_encoder(exc.errors())},
    )


def _unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    del request, exc
    return _error_response(500, "INTERNAL_ERROR", "Internal server error", None)


def create_app() -> FastAPI:
    """Create the FastAPI application with every placeholder router mounted."""
    application = FastAPI(
        title="CodeGuardian AI API",
        version="0.1.0",
        description="W0 foundation placeholder. Contracts: docs/contracts/.",
    )

    application.add_exception_handler(StarletteHTTPException, _http_exception_handler)
    application.add_exception_handler(HTTPException, _http_exception_handler)
    application.add_exception_handler(
        RequestValidationError, _validation_exception_handler
    )
    application.add_exception_handler(Exception, _unhandled_exception_handler)

    prefix = "/api/v1"
    for module in (health, auth, scans, findings, functions, reports, analytics, meta):
        application.include_router(module.router, prefix=prefix)

    return application


app = create_app()

__all__ = ["app", "create_app", "error_envelope"]
