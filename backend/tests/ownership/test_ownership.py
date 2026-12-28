"""Ownership helper and dependency behaviour (404 for missing/foreign/malformed)."""

from __future__ import annotations

import uuid

import pytest
from fastapi import Depends
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_owned_scan as owned_scan_dependency
from app.core.errors import AppError
from app.models import Scan, User
from app.services.ownership import get_owned_scan


def _assert_not_found(exc: AppError) -> None:
    assert exc.status_code == 404
    assert exc.code == "NOT_FOUND"
    assert exc.message == "Scan not found"
    assert exc.details is None


def test_owner_can_fetch_own_scan_by_uuid_and_string(
    db: Session, user_factory, make_scan
) -> None:
    user = user_factory(email="owner@example.com")
    scan = make_scan(user)

    by_uuid = get_owned_scan(db, scan.id, user)
    by_string = get_owned_scan(db, str(scan.id), user)
    assert by_uuid.id == scan.id
    assert by_string.id == scan.id
    assert by_uuid.user_id == user.id


def test_missing_scan_raises_404_not_found(db: Session, user_factory) -> None:
    user = user_factory(email="missing@example.com")
    with pytest.raises(AppError) as exc_info:
        get_owned_scan(db, str(uuid.uuid4()), user)
    _assert_not_found(exc_info.value)


def test_other_users_scan_raises_same_404_not_found(
    db: Session, user_factory, make_scan
) -> None:
    owner = user_factory(email="owner@example.com")
    intruder = user_factory(email="intruder@example.com")
    scan = make_scan(owner)

    with pytest.raises(AppError) as exc_info:
        get_owned_scan(db, scan.id, intruder)
    _assert_not_found(exc_info.value)


@pytest.mark.parametrize(
    "scan_id",
    ["", "not-a-uuid", "123", "00000000-0000-0000-0000-00000000000g", "../etc/passwd"],
)
def test_malformed_scan_id_raises_404_not_found(
    db: Session, user_factory, scan_id: str
) -> None:
    user = user_factory(email="malformed@example.com")
    with pytest.raises(AppError) as exc_info:
        get_owned_scan(db, scan_id, user)
    _assert_not_found(exc_info.value)


def test_get_owned_scan_dependency_via_temporary_route(
    app,
    auth_client: TestClient,
    other_auth_client: TestClient,
    auth_user: User,
    make_scan,
) -> None:
    owner_scan = make_scan(auth_user, summary={"marker": "owner"})

    @app.get("/api/v1/_test/owned-scans/{scan_id}")
    def read_owned_scan(
        scan: Scan = Depends(owned_scan_dependency),
        user: User = Depends(get_current_user),
    ) -> dict[str, str]:
        return {"scan_id": str(scan.id), "user_id": str(user.id)}

    ok = auth_client.get(f"/api/v1/_test/owned-scans/{owner_scan.id}")
    assert ok.status_code == 200, ok.text
    assert ok.json() == {
        "scan_id": str(owner_scan.id),
        "user_id": str(auth_user.id),
    }

    foreign = other_auth_client.get(f"/api/v1/_test/owned-scans/{owner_scan.id}")
    assert foreign.status_code == 404
    assert foreign.json() == {
        "error": {
            "code": "NOT_FOUND",
            "message": "Scan not found",
            "details": None,
        }
    }

    missing = auth_client.get(f"/api/v1/_test/owned-scans/{uuid.uuid4()}")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"
    assert missing.json()["error"]["message"] == "Scan not found"

    malformed = auth_client.get("/api/v1/_test/owned-scans/not-a-uuid")
    assert malformed.status_code == 404
    assert malformed.json()["error"]["code"] == "NOT_FOUND"

    # Unauthenticated callers still get 401 before ownership is resolved.
    unauthenticated = TestClient(app).get(
        f"/api/v1/_test/owned-scans/{owner_scan.id}"
    )
    assert unauthenticated.status_code == 401
    assert unauthenticated.json()["error"]["code"] == "UNAUTHENTICATED"
