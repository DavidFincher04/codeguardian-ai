"""Security helpers and session-token failure modes relevant to auth."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi import Response
from fastapi.testclient import TestClient

from app.core.config import Settings, settings
from app.core.security import (
    JWT_ALGORITHM,
    SESSION_COOKIE_NAME,
    TokenError,
    clear_session_cookie,
    create_session_token,
    decode_session_token,
    hash_password,
    needs_rehash,
    set_session_cookie,
    verify_password,
    verify_password_constant_time,
)


def _assert_unauthenticated(response) -> None:
    assert response.status_code == 401, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert body["error"]["code"] == "UNAUTHENTICATED"
    assert body["error"]["details"] is None


def test_hash_password_is_argon2id_and_verifies() -> None:
    password_hash = hash_password("Test-Passw0rd!")
    assert password_hash.startswith("$argon2id$")
    assert password_hash != "Test-Passw0rd!"
    assert verify_password("Test-Passw0rd!", password_hash)
    assert not verify_password("wrong", password_hash)
    assert not verify_password("Test-Passw0rd!", "not-a-hash")
    assert needs_rehash(password_hash) is False


def test_verify_password_constant_time_handles_unknown_user() -> None:
    assert verify_password_constant_time("anything", None) is False
    password_hash = hash_password("Test-Passw0rd!")
    assert verify_password_constant_time("Test-Passw0rd!", password_hash) is True
    assert verify_password_constant_time("wrong", password_hash) is False


def test_protected_routes_require_cookie(client: TestClient) -> None:
    _assert_unauthenticated(client.get("/api/v1/auth/me"))
    _assert_unauthenticated(client.post("/api/v1/auth/logout"))


def test_session_token_claims_and_expiry(user_factory) -> None:
    user = user_factory(email="claims@example.com")
    before = datetime.now(timezone.utc)
    token = create_session_token(user.id)
    payload = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[JWT_ALGORITHM],
        options={"require": ["sub", "iat", "exp"]},
    )
    assert payload["sub"] == str(user.id)
    assert set(payload) == {"sub", "iat", "exp"}
    assert payload["exp"] - payload["iat"] == settings.session_ttl_hours * 3600
    assert abs(payload["iat"] - int(before.timestamp())) <= 5
    assert decode_session_token(token) == str(user.id)


def test_session_token_custom_now_and_ttl() -> None:
    user_id = uuid.uuid4()
    fixed = datetime(2026, 1, 2, 3, 4, 5, tzinfo=timezone.utc)
    token = create_session_token(user_id, now=fixed, ttl_hours=2)
    decoded = jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[JWT_ALGORITHM],
        options={"verify_exp": False},
    )
    assert decoded["iat"] == int(fixed.timestamp())
    assert decoded["exp"] == int((fixed + timedelta(hours=2)).timestamp())


def test_expired_malformed_and_bad_tokens_rejected_by_me(
    client: TestClient, user_factory
) -> None:
    user = user_factory(email="expired@example.com")
    now = datetime.now(timezone.utc)
    expired = create_session_token(
        user.id, now=now - timedelta(hours=2), ttl_hours=1
    )
    wrong_secret = create_session_token(
        user.id, secret="wrong-secret-that-is-long-enough-for-hs256"
    )
    missing_exp = jwt.encode(
        {"sub": str(user.id), "iat": int(now.timestamp())},
        settings.jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    missing_sub = jwt.encode(
        {"iat": int(now.timestamp()), "exp": int((now + timedelta(hours=1)).timestamp())},
        settings.jwt_secret,
        algorithm=JWT_ALGORITHM,
    )
    non_uuid_sub = create_session_token("not-a-uuid")
    unknown_user = create_session_token(uuid.uuid4())
    malformed = "not-a-jwt"
    tampered = create_session_token(user.id)[:-2] + "xx"

    for token in (
        expired,
        wrong_secret,
        missing_exp,
        missing_sub,
        non_uuid_sub,
        unknown_user,
        malformed,
        tampered,
    ):
        client.cookies.set(SESSION_COOKIE_NAME, token)
        try:
            response = client.get("/api/v1/auth/me")
        finally:
            client.cookies.clear()
        _assert_unauthenticated(response)


def test_decode_session_token_raises_token_error_for_invalid_inputs(
    user_factory,
) -> None:
    user = user_factory(email="decode@example.com")
    now = datetime.now(timezone.utc)
    bad_tokens = [
        "garbage",
        create_session_token(
            user.id, secret="wrong-secret-that-is-long-enough-for-hs256"
        ),
        create_session_token(user.id, now=now - timedelta(hours=2), ttl_hours=1),
        create_session_token("not-a-uuid"),
    ]
    for token in bad_tokens:
        with pytest.raises(TokenError):
            decode_session_token(token)


def test_cookie_helpers_set_and_clear_matching_attributes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "cookie_secure", False)

    response = Response()
    set_session_cookie(response, "token-value")
    set_header = response.headers["set-cookie"]
    attrs = [part.strip().lower() for part in set_header.split(";")]
    assert set_header.startswith(f"{SESSION_COOKIE_NAME}=token-value")
    assert "httponly" in attrs
    assert "samesite=lax" in attrs
    assert "path=/" in attrs
    assert f"max-age={settings.session_ttl_hours * 3600}" in attrs
    assert not any(attr == "secure" or attr.startswith("secure=") for attr in attrs)

    cleared = Response()
    clear_session_cookie(cleared)
    clear_header = cleared.headers["set-cookie"]
    clear_attrs = [part.strip().lower() for part in clear_header.split(";")]
    assert clear_header.startswith(f'{SESSION_COOKIE_NAME}=""') or clear_header.startswith(
        f"{SESSION_COOKIE_NAME}=;"
    )
    assert "max-age=0" in clear_attrs
    assert "path=/" in clear_attrs
    assert "httponly" in clear_attrs
    assert "samesite=lax" in clear_attrs


def test_cookie_helpers_include_secure_in_production(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    production = Settings(_env_file=None, env="production", cookie_secure=False)
    monkeypatch.setattr(settings, "cookie_secure", production.cookie_secure)

    response = Response()
    set_session_cookie(response, "token-value")
    attrs = [part.strip().lower() for part in response.headers["set-cookie"].split(";")]
    assert "secure" in attrs

    cleared = Response()
    clear_session_cookie(cleared)
    clear_attrs = [
        part.strip().lower() for part in cleared.headers["set-cookie"].split(";")
    ]
    assert "secure" in clear_attrs
    assert "path=/" in clear_attrs
    assert "max-age=0" in clear_attrs
