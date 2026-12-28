"""Request/response platform contracts: error envelopes, headers, SPA, limits."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.errors import AppError, error_envelope
from app.core.rate_limit import SlidingWindowRateLimiter, limiter
from app.core.security import CONTENT_SECURITY_POLICY
from app.core.config import settings
from app.main import create_app

EXPECTED_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self'; connect-src 'self'; "
    "frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
)


def _assert_envelope(response, status: int, code: str):
    assert response.status_code == status, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], dict)
    return error


def _assert_security_headers(response) -> None:
    assert response.headers["content-security-policy"] == EXPECTED_CSP
    assert response.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"
    request_id = response.headers.get("x-request-id")
    assert request_id
    assert re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", request_id)


@pytest.fixture
def spa_dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text(
        "<!doctype html><html><body><div id='root'>SPA-INDEX-MARKER</div></body></html>",
        encoding="utf-8",
    )
    assets = dist / "assets"
    assets.mkdir()
    (assets / "app-abc123.js").write_text(
        "console.log('spa-asset-marker');", encoding="utf-8"
    )
    (dist / "styles.css").write_text("body { color: red; }", encoding="utf-8")
    monkeypatch.setattr(settings, "frontend_dist_dir", dist)
    return dist


def test_error_envelope_helper_shape_and_details_normalization() -> None:
    assert error_envelope("NOT_FOUND", "Missing", None) == {
        "error": {"code": "NOT_FOUND", "message": "Missing", "details": None}
    }
    assert error_envelope("VALIDATION_ERROR", "Bad", ["a", "b"]) == {
        "error": {
            "code": "VALIDATION_ERROR",
            "message": "Bad",
            "details": {"detail": ["a", "b"]},
        }
    }
    assert error_envelope("CONFLICT", "Conflict", "reason") == {
        "error": {
            "code": "CONFLICT",
            "message": "Conflict",
            "details": {"detail": "reason"},
        }
    }
    app_error = AppError("RATE_LIMITED", "Slow down", 429, ["x"], headers={"Retry-After": "2"})
    assert app_error.status_code == 429
    assert app_error.details == {"detail": ["x"]}
    assert app_error.headers == {"Retry-After": "2"}


def test_validation_404_405_errors_use_envelope_and_security_headers(
    spa_dist: Path, client: TestClient
) -> None:
    validation = client.post(
        "/api/v1/auth/register",
        json={"email": "valid@example.com", "password": "short"},
    )
    error = _assert_envelope(validation, 422, "VALIDATION_ERROR")
    assert isinstance(error["details"], dict)
    errors = error["details"]["errors"]
    assert isinstance(errors, list) and errors
    assert any(entry.get("loc") == ["body", "password"] for entry in errors)
    _assert_security_headers(validation)

    for path in (
        "/api/v1/does-not-exist",
        "/api/does-not-exist",
        "/api",
        "/api/v1/scans/not-a-route/extra",
    ):
        response = client.get(path)
        _assert_envelope(response, 404, "NOT_FOUND")
        assert "SPA-INDEX-MARKER" not in response.text
        _assert_security_headers(response)

    method_not_allowed = client.post("/api/v1/health")
    _assert_envelope(method_not_allowed, 405, "VALIDATION_ERROR")
    _assert_security_headers(method_not_allowed)

    unauthenticated = client.get("/api/v1/auth/me")
    _assert_envelope(unauthenticated, 401, "UNAUTHENTICATED")
    _assert_security_headers(unauthenticated)


def test_unhandled_exception_returns_safe_500_envelope(app, monkeypatch) -> None:
    secret_marker = "TOP-SECRET-VALUE-/internal/path/leak.py"

    @app.get("/api/v1/_test/boom")
    def boom() -> dict[str, str]:
        raise RuntimeError(secret_marker)

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/api/v1/_test/boom", headers={"X-Request-ID": "req-boom-1"})

    error = _assert_envelope(response, 500, "INTERNAL_ERROR")
    assert error["message"] == "Internal server error"
    assert error["details"] is None
    text = response.text
    assert secret_marker not in text
    assert "Traceback" not in text
    assert "RuntimeError" not in text
    assert "leak.py" not in text
    assert response.headers["x-request-id"] == "req-boom-1"
    _assert_security_headers(response)


def test_app_error_handler_uses_envelope_and_request_id(app) -> None:
    @app.get("/api/v1/_test/app-error")
    def app_error_route() -> dict[str, str]:
        raise AppError("CONFLICT", "Resource conflict", 409, {"field": "name"})

    with TestClient(app) as client:
        response = client.get(
            "/api/v1/_test/app-error", headers={"X-Request-ID": "req-conflict-9"}
        )
    error = _assert_envelope(response, 409, "CONFLICT")
    assert error["message"] == "Resource conflict"
    assert error["details"] == {"field": "name"}
    assert response.headers["x-request-id"] == "req-conflict-9"
    _assert_security_headers(response)


def test_spa_serving_fallback_assets_cache_and_request_id(
    spa_dist: Path, client: TestClient
) -> None:
    root = client.get("/")
    assert root.status_code == 200, root.text
    assert root.headers["content-type"].startswith("text/html; charset=utf-8")
    assert "SPA-INDEX-MARKER" in root.text
    assert root.headers["cache-control"] == "no-cache"
    _assert_security_headers(root)

    fallback = client.get("/app/dashboard", headers={"X-Request-ID": "req-spa-123"})
    assert fallback.status_code == 200, fallback.text
    assert "SPA-INDEX-MARKER" in fallback.text
    assert fallback.headers["content-type"].startswith("text/html; charset=utf-8")
    assert fallback.headers["cache-control"] == "no-cache"
    assert fallback.headers["x-request-id"] == "req-spa-123"
    _assert_security_headers(fallback)

    asset = client.get("/assets/app-abc123.js")
    assert asset.status_code == 200, asset.text
    assert asset.headers["content-type"].startswith("text/javascript; charset=utf-8")
    assert "spa-asset-marker" in asset.text
    assert asset.headers["cache-control"] == "public, max-age=31536000, immutable"
    _assert_security_headers(asset)

    style = client.get("/styles.css")
    assert style.status_code == 200
    assert style.headers["content-type"].startswith("text/css; charset=utf-8")
    assert style.headers["cache-control"] == "public, max-age=3600"
    _assert_security_headers(style)

    unknown_api = client.get("/api/v1/nope")
    _assert_envelope(unknown_api, 404, "NOT_FOUND")
    assert "SPA-INDEX-MARKER" not in unknown_api.text
    _assert_security_headers(unknown_api)


def test_invalid_request_id_is_replaced_with_generated_id(client: TestClient) -> None:
    response = client.get("/api/v1/nope", headers={"X-Request-ID": "bad/id"})
    _assert_envelope(response, 404, "NOT_FOUND")
    request_id = response.headers["x-request-id"]
    assert request_id != "bad/id"
    assert re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", request_id)


def test_missing_spa_build_gives_json_hint_at_root_and_json_404_elsewhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, client: TestClient
) -> None:
    missing = tmp_path / "missing-dist"
    monkeypatch.setattr(settings, "frontend_dist_dir", missing)

    root = client.get("/")
    assert root.status_code == 200
    assert root.headers["content-type"].startswith("application/json")
    body = root.json()
    assert body["api"] == "/api/v1"
    assert "build" in body["message"].lower()
    _assert_security_headers(root)

    route = client.get("/app/dashboard")
    _assert_envelope(route, 404, "NOT_FOUND")
    assert "text/html" not in route.headers["content-type"]
    _assert_security_headers(route)

    unknown_api = client.get("/api/v1/anything")
    _assert_envelope(unknown_api, 404, "NOT_FOUND")


def test_no_cors_headers_added(client: TestClient) -> None:
    response = client.get(
        "/api/v1/auth/me",
        headers={"Origin": "https://evil.example"},
    )
    _assert_envelope(response, 401, "UNAUTHENTICATED")
    assert "access-control-allow-origin" not in response.headers
    assert "access-control-allow-credentials" not in response.headers


def test_rate_limiter_sliding_window_scopes_and_reset(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    clock = [1000.0]
    monkeypatch.setattr("app.core.rate_limit.time.monotonic", lambda: clock[0])
    limited = SlidingWindowRateLimiter(limit=2, window_seconds=5.0)

    limited.check("login", "10.0.0.1")
    limited.check("login", "10.0.0.1")
    with pytest.raises(AppError) as exc_info:
        limited.check("login", "10.0.0.1")
    error = exc_info.value
    assert error.status_code == 429
    assert error.code == "RATE_LIMITED"
    assert error.details == {"retry_after_seconds": 5}
    assert error.headers == {"Retry-After": "5"}

    # Different scope and different IP are independent buckets.
    limited.check("register", "10.0.0.1")
    limited.check("login", "10.0.0.2")

    clock[0] += 5.1
    limited.check("login", "10.0.0.1")
    limited.reset()
    limited.check("login", "10.0.0.1")
    limited.check("login", "10.0.0.1")


def test_rate_limiter_can_be_disabled_via_settings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core import rate_limit

    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(rate_limit.limiter, "limit", 1)
    rate_limit.reset_rate_limits()
    # Would raise if enabled because the limit is 1.
    rate_limit.check_rate_limit("login", "10.0.0.9")
    rate_limit.check_rate_limit("login", "10.0.0.9")
    assert rate_limit.limiter._hits == {}
    assert limiter.limit == 1


def test_get_client_ip_uses_peer_address_and_ignores_forwarded_for() -> None:
    from starlette.requests import Request

    from app.api.deps import get_client_ip

    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/auth/login",
        "headers": [(b"x-forwarded-for", b"203.0.113.10, 10.0.0.1")],
        "client": ("192.0.2.5", 54321),
    }
    assert get_client_ip(Request(scope)) == "192.0.2.5"

    scope_no_client = {**scope, "client": None}
    assert get_client_ip(Request(scope_no_client)) == "unknown"
