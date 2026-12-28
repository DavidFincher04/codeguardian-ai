"""Error types and handlers producing the §2.2 error envelope (owner W2).

Every non-2xx JSON response has the shape::

    {"error": {"code": "...", "message": "...", "details": {...} | null}}

``details`` is always an object or ``null`` (never a bare list or string).
Security headers and the request id are attached here as well so responses
produced by the outermost exception handler still carry them.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.security import apply_security_headers

logger = logging.getLogger("app.errors")

# Stable HTTP status -> envelope code mapping. 405 maps to VALIDATION_ERROR as
# frozen by W0's smoke test; this is documented in docs/handoffs/W2.md.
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


def _normalize_details(details: Any) -> dict[str, Any] | None:
    """Ensure ``details`` is an object or ``None`` (never a bare list/string)."""
    if details is None:
        return None
    if isinstance(details, dict):
        return details
    return {"detail": details}


class AppError(Exception):
    """Application error rendered as the standard error envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        details: Any = None,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = _normalize_details(details)
        self.headers = headers


def error_envelope(code: str, message: str, details: Any = None) -> dict[str, Any]:
    """Build the §2.2 error envelope ``{"error": {code, message, details}}``."""
    return {
        "error": {
            "code": code,
            "message": message,
            "details": _normalize_details(details),
        }
    }


def error_response(
    status_code: int,
    code: str,
    message: str,
    details: Any = None,
    *,
    headers: dict[str, str] | None = None,
    request_id: str | None = None,
) -> JSONResponse:
    """Build a JSON error response carrying the standard envelope."""
    response = JSONResponse(
        status_code=status_code,
        content=jsonable_encoder(error_envelope(code, message, details)),
        headers=headers,
    )
    apply_security_headers(response.headers)
    if request_id and request_id != "-":
        response.headers["X-Request-ID"] = request_id
    return response


def _request_id(request: Request) -> str | None:
    try:
        return getattr(request.state, "request_id", None)
    except Exception:  # pragma: no cover - defensive for odd ASGI scopes
        return None


async def app_error_handler(request: Request, exc: AppError) -> JSONResponse:
    request_id = _request_id(request)
    if exc.status_code >= 500:
        logger.error(
            "request_id=%s app_error code=%s status=%s",
            request_id or "-",
            exc.code,
            exc.status_code,
        )
    return error_response(
        exc.status_code,
        exc.code,
        exc.message,
        exc.details,
        headers=exc.headers,
        request_id=request_id,
    )


async def http_exception_handler(
    request: Request, exc: StarletteHTTPException
) -> JSONResponse:
    status_code = exc.status_code
    default_code = _HTTP_CODES.get(status_code)
    if default_code is None:
        default_code = "INTERNAL_ERROR" if status_code >= 500 else "VALIDATION_ERROR"
    default_message = _DEFAULT_MESSAGES.get(status_code, "Request failed")
    request_id = _request_id(request)

    detail = exc.detail
    if isinstance(detail, dict) and "code" in detail and "message" in detail:
        return error_response(
            status_code,
            str(detail["code"]),
            str(detail["message"]),
            detail.get("details"),
            headers=getattr(exc, "headers", None),
            request_id=request_id,
        )
    if isinstance(detail, str) and detail:
        message = detail
    else:
        message = default_message
    return error_response(
        status_code,
        default_code,
        message,
        None,
        headers=getattr(exc, "headers", None),
        request_id=request_id,
    )


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    # Each entry carries the field location (loc), message (msg) and type.
    return error_response(
        422,
        "VALIDATION_ERROR",
        "Request validation failed",
        {"errors": jsonable_encoder(exc.errors())},
        request_id=_request_id(request),
    )


async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    # Stack traces stay server-side only; never leak paths, secrets or SQL.
    logger.error(
        "request_id=%s unhandled_exception type=%s",
        _request_id(request) or "-",
        type(exc).__name__,
        exc_info=(type(exc), exc, exc.__traceback__),
    )
    return error_response(
        500,
        "INTERNAL_ERROR",
        "Internal server error",
        None,
        request_id=_request_id(request),
    )


__all__ = [
    "AppError",
    "app_error_handler",
    "error_envelope",
    "error_response",
    "http_exception_handler",
    "unhandled_exception_handler",
    "validation_exception_handler",
]
