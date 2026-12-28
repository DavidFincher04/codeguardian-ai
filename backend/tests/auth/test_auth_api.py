"""Auth API behaviour: register, login, logout, me, validation and rate limits."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.rate_limit import limiter
from app.core.security import (
    SESSION_COOKIE_NAME,
    decode_session_token,
    verify_password,
)
from app.models import User
from app.services import auth_service


def _error(response, status: int, code: str) -> dict[str, Any]:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    assert error["details"] is None or isinstance(error["details"], dict)
    return error


def _set_cookie_header(response) -> str:
    headers = [
        value
        for name, value in response.headers.multi_items()
        if name.lower() == "set-cookie" and value.startswith(f"{SESSION_COOKIE_NAME}=")
    ]
    assert len(headers) == 1, response.headers
    return headers[0]


def _cookie_attrs(header: str) -> list[str]:
    return [part.strip().lower() for part in header.split(";")]


def _assert_user_body(body: dict[str, Any], *, email: str, display_name: str | None) -> None:
    assert set(body) == {"id", "email", "display_name", "created_at"}
    assert body["email"] == email
    assert body["display_name"] == display_name
    assert isinstance(body["id"], str) and len(body["id"]) == 36
    assert isinstance(body["created_at"], str) and body["created_at"].endswith("Z")


def _assert_no_secret_material(response, password: str) -> None:
    text = response.text
    assert password not in text
    assert "$argon2id$" not in text
    assert "password_hash" not in text
    assert SESSION_COOKIE_NAME not in text
    assert "eyJ" not in text  # no JWT in any JSON body


def test_register_sets_cookie_stores_argon2id_hash_and_returns_user(
    client: TestClient, db: Session
) -> None:
    password = "Str0ng-Passw0rd!"
    response = client.post(
        "/api/v1/auth/register",
        json={
            "email": "  Alice@Example.COM  ",
            "password": password,
            "display_name": "  Alice  ",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    _assert_user_body(body, email="alice@example.com", display_name="Alice")
    _assert_no_secret_material(response, password)

    header = _set_cookie_header(response)
    attrs = _cookie_attrs(header)
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert "path=/" in attrs
    assert f"max-age={settings.session_ttl_hours * 3600}" in attrs
    assert not any(attr == "secure" or attr.startswith("secure=") for attr in attrs)

    token = response.cookies.get(SESSION_COOKIE_NAME)
    assert token
    assert token not in response.text
    assert decode_session_token(token) == body["id"]

    stored = db.execute(select(User).where(User.email == "alice@example.com")).scalar_one()
    assert str(stored.id) == body["id"]
    assert stored.password_hash.startswith("$argon2id$")
    assert stored.password_hash != password
    assert verify_password(password, stored.password_hash)
    assert not verify_password("wrong-password", stored.password_hash)

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200, me.text
    assert me.json() == body


def test_register_without_display_name_and_boundary_password(client: TestClient) -> None:
    password = "12345678"  # exactly the minimum length
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "nodisplay@example.com", "password": password},
    )
    assert response.status_code == 201, response.text
    _assert_user_body(response.json(), email="nodisplay@example.com", display_name=None)
    _assert_no_secret_material(response, password)


def test_login_normalizes_email_and_sets_cookie(client: TestClient, user_factory) -> None:
    user = user_factory(email="login@example.com", display_name="Login User")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "  LOGIN@Example.com ", "password": "Test-Passw0rd!"},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    _assert_user_body(body, email=user.email, display_name="Login User")
    assert body["id"] == str(user.id)
    _assert_no_secret_material(response, "Test-Passw0rd!")

    header = _set_cookie_header(response)
    attrs = _cookie_attrs(header)
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert "path=/" in attrs
    assert not any(attr == "secure" or attr.startswith("secure=") for attr in attrs)
    token = response.cookies.get(SESSION_COOKIE_NAME)
    assert token and decode_session_token(token) == str(user.id)

    me = client.get("/api/v1/auth/me")
    assert me.status_code == 200
    assert me.json() == body


def test_logout_clears_cookie_and_requires_auth(
    client: TestClient, user_factory
) -> None:
    user_factory(email="logout@example.com")
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "logout@example.com", "password": "Test-Passw0rd!"},
    )
    assert login.status_code == 200

    logout = client.post("/api/v1/auth/logout")
    assert logout.status_code == 204
    assert logout.content == b""
    header = _set_cookie_header(logout)
    attrs = _cookie_attrs(header)
    assert "max-age=0" in attrs
    assert "path=/" in attrs
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert not any(attr == "secure" or attr.startswith("secure=") for attr in attrs)

    me = client.get("/api/v1/auth/me")
    _error(me, 401, "UNAUTHENTICATED")

    unauthenticated_logout = client.post("/api/v1/auth/logout")
    _error(unauthenticated_logout, 401, "UNAUTHENTICATED")


def test_duplicate_email_returns_409_email_taken(client: TestClient) -> None:
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "dupe@example.com", "password": "Test-Passw0rd!"},
    )
    assert first.status_code == 201

    second = client.post(
        "/api/v1/auth/register",
        json={"email": "  DUPE@example.com ", "password": "Another-Passw0rd!"},
    )
    error = _error(second, 409, "EMAIL_TAKEN")
    assert isinstance(error["details"], dict)
    assert "set-cookie" not in second.headers


@pytest.mark.parametrize(
    "email",
    [
        "not-an-email",
        "a@b",
        "a b@example.com",
        "user@@example.com",
        "user@example..com",
        "user@.example.com",
        "@example.com",
    ],
)
def test_register_rejects_invalid_email_shape(client: TestClient, email: str) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "Test-Passw0rd!"},
    )
    error = _error(response, 422, "VALIDATION_ERROR")
    assert isinstance(error["details"], dict)
    errors = error["details"].get("errors")
    assert isinstance(errors, list) and errors
    assert any("body" in entry.get("loc", []) for entry in errors)
    assert "set-cookie" not in response.headers


@pytest.mark.parametrize("password", ["short", "", "x" * 129])
def test_register_rejects_invalid_password_length(client: TestClient, password: str) -> None:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "password@example.com", "password": password},
    )
    error = _error(response, 422, "VALIDATION_ERROR")
    errors = error["details"]["errors"]
    assert any(entry.get("loc") == ["body", "password"] for entry in errors)


def test_register_missing_fields_and_malformed_json_use_envelope(
    client: TestClient,
) -> None:
    missing = client.post("/api/v1/auth/register", json={"email": "missing@example.com"})
    _error(missing, 422, "VALIDATION_ERROR")

    malformed = client.post(
        "/api/v1/auth/register",
        content=b"{not valid json",
        headers={"Content-Type": "application/json"},
    )
    _error(malformed, 422, "VALIDATION_ERROR")


def test_wrong_password_and_unknown_email_share_generic_401(
    client: TestClient, user_factory
) -> None:
    user_factory(email="known@example.com")
    wrong_password = client.post(
        "/api/v1/auth/login",
        json={"email": "known@example.com", "password": "Wrong-Passw0rd!"},
    )
    wrong_error = _error(wrong_password, 401, "INVALID_CREDENTIALS")
    assert wrong_error["details"] is None
    assert "set-cookie" not in wrong_password.headers

    unknown_email = client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@example.com", "password": "Wrong-Passw0rd!"},
    )
    unknown_error = _error(unknown_email, 401, "INVALID_CREDENTIALS")
    assert unknown_error == wrong_error
    assert unknown_email.json() == wrong_password.json()
    assert "set-cookie" not in unknown_email.headers


def test_login_body_is_unconstrained_short_password_is_401_not_422(
    client: TestClient, user_factory
) -> None:
    user_factory(email="d14@example.com")
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "d14@example.com", "password": "x"},
    )
    _error(response, 401, "INVALID_CREDENTIALS")


def test_unknown_email_still_verifies_against_dummy_hash(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[tuple[str, str | None]] = []
    original = auth_service.verify_password_constant_time

    def spy(password: str, password_hash: str | None) -> bool:
        calls.append((password, password_hash))
        return original(password, password_hash)

    monkeypatch.setattr(auth_service, "verify_password_constant_time", spy)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "missing-user@example.com", "password": "Some-Passw0rd!"},
    )
    _error(response, 401, "INVALID_CREDENTIALS")
    assert calls == [("Some-Passw0rd!", None)]


def test_login_rehashes_password_when_needs_update(
    client: TestClient, db: Session, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user = user_factory(email="rehash@example.com")
    old_hash = user.password_hash

    monkeypatch.setattr(auth_service, "needs_rehash", lambda _hash: True)
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "rehash@example.com", "password": "Test-Passw0rd!"},
    )
    assert response.status_code == 200, response.text

    db.expire_all()
    refreshed = db.get(User, user.id)
    assert refreshed is not None
    assert refreshed.password_hash != old_hash
    assert refreshed.password_hash.startswith("$argon2id$")
    assert verify_password("Test-Passw0rd!", refreshed.password_hash)


def test_register_cookie_includes_secure_only_when_configured(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "cookie_secure", True)
    response = client.post(
        "/api/v1/auth/register",
        json={"email": "secure@example.com", "password": "Test-Passw0rd!"},
    )
    assert response.status_code == 201, response.text
    header = _set_cookie_header(response)
    attrs = _cookie_attrs(header)
    assert "secure" in attrs
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert "path=/" in attrs
    assert f"max-age={settings.session_ttl_hours * 3600}" in attrs


def test_register_rate_limited_per_ip_scope(
    client: TestClient, db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(limiter, "limit", 1)
    first = client.post(
        "/api/v1/auth/register",
        json={"email": "first-rl@example.com", "password": "Test-Passw0rd!"},
    )
    assert first.status_code == 201, first.text

    second = client.post(
        "/api/v1/auth/register",
        json={"email": "second-rl@example.com", "password": "Test-Passw0rd!"},
    )
    error = _error(second, 429, "RATE_LIMITED")
    assert isinstance(error["details"], dict)
    assert error["details"]["retry_after_seconds"] >= 1
    assert int(second.headers["Retry-After"]) >= 1
    assert "set-cookie" not in second.headers

    emails = db.execute(select(User.email)).scalars().all()
    assert emails == ["first-rl@example.com"]


def test_login_rate_limited_per_ip_scope(
    client: TestClient, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    user_factory(email="login-rl@example.com")
    monkeypatch.setattr(limiter, "limit", 1)
    payload = {"email": "login-rl@example.com", "password": "Test-Passw0rd!"}

    first = client.post("/api/v1/auth/login", json=payload)
    assert first.status_code == 200, first.text

    second = client.post("/api/v1/auth/login", json=payload)
    error = _error(second, 429, "RATE_LIMITED")
    assert error["details"]["retry_after_seconds"] >= 1
    assert "set-cookie" not in second.headers


def test_rate_limiting_can_be_disabled_for_register_and_login(
    client: TestClient, user_factory, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(settings, "rate_limit_enabled", False)
    monkeypatch.setattr(limiter, "limit", 1)

    first_register = client.post(
        "/api/v1/auth/register",
        json={"email": "off-one@example.com", "password": "Test-Passw0rd!"},
    )
    second_register = client.post(
        "/api/v1/auth/register",
        json={"email": "off-two@example.com", "password": "Test-Passw0rd!"},
    )
    assert first_register.status_code == 201, first_register.text
    assert second_register.status_code == 201, second_register.text

    payload = {"email": "off-one@example.com", "password": "Test-Passw0rd!"}
    assert client.post("/api/v1/auth/login", json=payload).status_code == 200
    assert client.post("/api/v1/auth/login", json=payload).status_code == 200
