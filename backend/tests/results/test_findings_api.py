"""Findings API tests (W7): ownership, filters, ordering, pagination, schema."""

from __future__ import annotations

import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.schemas import Finding, Page
from tests.results.helpers import (
    FIXTURE_FILE_IDS,
    FIXTURE_SCAN_ID,
    fixture_files,
    load_fixture,
    seed_fixture_scan,
)

CANONICAL_IDS = [
    "d1000000-0000-4000-8000-000000000001",  # high 16 app.js
    "d1000000-0000-4000-8000-000000000002",  # high 16 vulnerable.py
    "d1000000-0000-4000-8000-000000000003",  # high 21 vulnerable.py
    "d1000000-0000-4000-8000-000000000004",  # medium 6 utils.ts
    "d1000000-0000-4000-8000-000000000005",  # medium 10 app.js
    "d1000000-0000-4000-8000-000000000006",  # medium 21 app.js
    "d1000000-0000-4000-8000-000000000007",  # medium 27 vulnerable.py
    "d1000000-0000-4000-8000-000000000008",  # medium 32 vulnerable.py
    "d1000000-0000-4000-8000-000000000009",  # low 11 vulnerable.py
]


@pytest.fixture
def seeded_scan(db: Session, auth_user, make_scan):
    return seed_fixture_scan(db, make_scan, auth_user)


def test_findings_returns_canonical_order_and_exact_fields(
    auth_client: TestClient, seeded_scan
) -> None:
    response = auth_client.get(f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["total"] == 9
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == CANONICAL_IDS

    page = Page[Finding].model_validate(body)
    assert len(page.items) == 9

    fixture_items = {
        item["id"]: item
        for item in load_fixture("sample-findings.json")["items"]
    }
    files = {
        file_id: (filename, language)
        for file_id, filename, language, _ in fixture_files()
    }
    result_fields = set(Finding.model_fields)
    for item in body["items"]:
        expected = fixture_items[item["id"]]
        assert set(item) == result_fields
        filename, language = files[expected["file_id"]]
        assert item["scan_id"] == FIXTURE_SCAN_ID
        assert item["filename"] == filename
        assert item["language"] == language
        # Response fills filename/language from scan_files; the stored fixture
        # already uses the same values for all remaining fields.
        for key, value in expected.items():
            if key in {"filename", "language"}:
                continue
            assert item[key] == value, key


def test_findings_filters_by_severity_and_source(
    auth_client: TestClient, seeded_scan
) -> None:
    high = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params={"severity": "high"}
    )
    assert high.status_code == 200
    assert high.json()["total"] == 3
    assert {item["severity"] for item in high.json()["items"]} == {"high"}

    medium = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params={"severity": "medium"}
    )
    assert medium.json()["total"] == 5
    assert len(medium.json()["items"]) == 5

    semgrep = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params={"source": "semgrep"}
    )
    assert semgrep.json()["total"] == 4
    assert {item["source"] for item in semgrep.json()["items"]} == {"semgrep"}

    bandit = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params={"source": "bandit"}
    )
    assert bandit.json()["total"] == 5


def test_findings_filters_by_language_cwe_and_file_id(
    auth_client: TestClient, seeded_scan
) -> None:
    python = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"language": "python"},
    )
    assert python.status_code == 200
    assert python.json()["total"] == 5
    assert {item["language"] for item in python.json()["items"]} == {"python"}

    cwe = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params={"cwe": "CWE-79"}
    )
    assert cwe.json()["total"] == 2
    assert [item["id"] for item in cwe.json()["items"]] == [
        "d1000000-0000-4000-8000-000000000004",
        "d1000000-0000-4000-8000-000000000005",
    ]

    by_file = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"file_id": FIXTURE_FILE_IDS["app.js"]},
    )
    assert by_file.json()["total"] == 3
    assert {item["filename"] for item in by_file.json()["items"]} == {"app.js"}

    combined = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={
            "severity": "medium",
            "language": "javascript",
            "source": "semgrep",
            "cwe": "CWE-79",
        },
    )
    assert combined.json()["total"] == 1
    assert combined.json()["items"][0]["id"] == (
        "d1000000-0000-4000-8000-000000000005"
    )


def test_findings_pagination_keeps_total_before_slicing(
    auth_client: TestClient, seeded_scan
) -> None:
    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"limit": 2, "offset": 2},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 9
    assert body["limit"] == 2
    assert body["offset"] == 2
    assert [item["id"] for item in body["items"]] == CANONICAL_IDS[2:4]

    last = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"limit": 100, "offset": 8},
    )
    assert last.json()["total"] == 9
    assert [item["id"] for item in last.json()["items"]] == CANONICAL_IDS[8:]

    beyond = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"offset": 50},
    )
    assert beyond.status_code == 200
    assert beyond.json()["items"] == []
    assert beyond.json()["total"] == 9


def test_findings_null_start_line_orders_last_within_severity(
    auth_client: TestClient, db: Session, auth_user, make_scan
) -> None:
    from tests.results.helpers import add_file, add_finding

    scan = make_scan(auth_user, status="completed")
    scan_file = add_file(db, scan, "b.py", "python")
    add_finding(
        db,
        scan,
        scan_file,
        finding_id="e1000000-0000-4000-8000-000000000003",
        severity="high",
        start_line=None,
        commit=False,
    )
    add_finding(
        db,
        scan,
        scan_file,
        finding_id="e1000000-0000-4000-8000-000000000001",
        severity="high",
        start_line=20,
        commit=False,
    )
    add_finding(
        db,
        scan,
        scan_file,
        finding_id="e1000000-0000-4000-8000-000000000002",
        severity="critical",
        start_line=None,
        commit=False,
    )
    db.commit()

    response = auth_client.get(f"/api/v1/scans/{scan.id}/findings")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [
        "e1000000-0000-4000-8000-000000000002",  # critical with null line
        "e1000000-0000-4000-8000-000000000001",  # high line 20
        "e1000000-0000-4000-8000-000000000003",  # high null last
    ]


@pytest.mark.parametrize(
    "params",
    [
        {"severity": "bogus"},
        {"source": "other"},
        {"language": "rust"},
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"limit": "abc"},
    ],
)
def test_findings_invalid_query_returns_422_envelope(
    auth_client: TestClient, seeded_scan, params: dict
) -> None:
    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings", params=params
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "VALIDATION_ERROR"
    assert body["error"]["message"] == "Request validation failed"


def test_findings_invalid_or_unknown_file_id_returns_empty_page(
    auth_client: TestClient, seeded_scan
) -> None:
    for file_id in ["not-a-uuid", str(uuid.uuid4())]:
        response = auth_client.get(
            f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
            params={"file_id": file_id},
        )
        assert response.status_code == 200
        assert response.json() == {
            "items": [],
            "total": 0,
            "limit": 20,
            "offset": 0,
        }


def test_findings_foreign_file_id_from_other_scan_returns_empty(
    auth_client: TestClient, db: Session, auth_user, seeded_scan, make_scan
) -> None:
    from tests.results.helpers import add_file

    other_scan = make_scan(auth_user, status="completed")
    other_file = add_file(db, other_scan, "other.py", "python")

    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/findings",
        params={"file_id": str(other_file.id)},
    )
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["total"] == 0


def test_findings_ownership_hides_foreign_missing_and_malformed_scans(
    db: Session,
    auth_user,
    auth_client: TestClient,
    other_auth_client: TestClient,
    make_scan,
) -> None:
    foreign_scan = seed_fixture_scan(
        db, make_scan, other_auth_client.user, db_commit=True
    )
    for client, scan_id in [
        (auth_client, str(foreign_scan.id)),
        (auth_client, str(uuid.uuid4())),
        (auth_client, "not-a-uuid"),
    ]:
        response = client.get(f"/api/v1/scans/{scan_id}/findings")
        assert response.status_code == 404
        assert response.json() == {
            "error": {
                "code": "NOT_FOUND",
                "message": "Scan not found",
                "details": None,
            }
        }


def test_findings_requires_authentication(app, db: Session, auth_user, make_scan) -> None:
    scan = seed_fixture_scan(db, make_scan, auth_user)
    response = TestClient(app).get(f"/api/v1/scans/{scan.id}/findings")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_findings_empty_scan_returns_empty_page(
    auth_client: TestClient, auth_user, make_scan
) -> None:
    scan = make_scan(auth_user, status="completed", summary={})
    response = auth_client.get(f"/api/v1/scans/{scan.id}/findings")
    assert response.status_code == 200
    assert response.json() == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
    }
