"""Analytics summary API tests (W7): scoping, counts, recent scans, CWEs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.schemas import AnalyticsSummary
from tests.results.helpers import (
    add_file,
    add_finding,
    add_function,
    seed_fixture_scan,
)


def test_analytics_fixture_summary_matches_schema(
    auth_client: TestClient, db: Session, auth_user, make_scan
) -> None:
    seed_fixture_scan(db, make_scan, auth_user)

    response = auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200, response.text
    body = response.json()

    parsed = AnalyticsSummary.model_validate(body)
    assert parsed.scans_total == 1
    assert parsed.scans_completed == 0
    assert parsed.scans_partial == 1
    assert parsed.scans_failed == 0
    assert parsed.scans_in_progress == 0
    assert parsed.findings_total == 9
    assert body["findings_by_severity"] == {
        "critical": 0,
        "high": 3,
        "medium": 5,
        "low": 1,
        "info": 0,
    }
    assert body["findings_by_language"] == {
        "python": 5,
        "javascript": 3,
        "typescript": 1,
    }
    assert "c" not in body["findings_by_language"]
    assert body["top_cwes"] == [
        {"cwe": "CWE-79", "count": 2},
        {"cwe": "CWE-95", "count": 2},
        {"cwe": "CWE-327", "count": 1},
        {"cwe": "CWE-328", "count": 1},
        {"cwe": "CWE-502", "count": 1},
        {"cwe": "CWE-78", "count": 1},
        {"cwe": "CWE-798", "count": 1},
    ]
    assert parsed.functions_scored == 4
    assert parsed.functions_high_risk == 1

    assert len(body["recent_scans"]) == 1
    recent = body["recent_scans"][0]
    assert recent["id"] == "11111111-1111-4111-8111-111111111111"
    assert recent["status"] == "partial"
    assert recent["stage"] == "done"
    assert recent["progress"] == 100
    assert recent["source_kind"] == "files"
    assert recent["summary"]["files_total"] == 5
    assert recent["summary"]["findings_total"] == 9
    assert recent["summary"]["graph_mode"] == "full"


def test_analytics_empty_user_returns_zeroes(
    other_auth_client: TestClient,
) -> None:
    response = other_auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200
    body = response.json()
    AnalyticsSummary.model_validate(body)
    assert body["scans_total"] == 0
    assert body["scans_completed"] == 0
    assert body["scans_partial"] == 0
    assert body["scans_failed"] == 0
    assert body["scans_in_progress"] == 0
    assert body["findings_total"] == 0
    assert body["findings_by_severity"] == {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    assert body["findings_by_language"] == {}
    assert body["top_cwes"] == []
    assert body["functions_scored"] == 0
    assert body["functions_high_risk"] == 0
    assert body["recent_scans"] == []


def test_analytics_isolated_per_user(
    db: Session,
    auth_client: TestClient,
    other_auth_client: TestClient,
    auth_user,
    make_scan,
) -> None:
    seed_fixture_scan(db, make_scan, auth_user)
    baseline = auth_client.get("/api/v1/analytics/summary").json()

    # Bob owns a scan with one critical finding and one high-risk function.
    bob = other_auth_client.user
    bob_scan = make_scan(bob, status="completed", progress=100, summary={})
    bob_file = add_file(db, bob_scan, "bob.js", "javascript")
    add_finding(
        db,
        bob_scan,
        bob_file,
        source="semgrep",
        severity="critical",
        cwe="CWE-79",
        commit=False,
    )
    add_function(
        db,
        bob_scan,
        bob_file,
        status="scored",
        risk_band="high",
        risk_probability=0.9,
        commit=False,
    )
    db.commit()

    # Alice's numbers are unchanged by Bob's rows.
    alice_after = auth_client.get("/api/v1/analytics/summary").json()
    assert alice_after["scans_total"] == baseline["scans_total"] == 1
    assert alice_after["findings_total"] == baseline["findings_total"] == 9
    assert alice_after["findings_by_severity"] == baseline["findings_by_severity"]
    assert alice_after["functions_scored"] == 4
    assert alice_after["functions_high_risk"] == 1
    assert alice_after["top_cwes"] == baseline["top_cwes"]
    assert [s["id"] for s in alice_after["recent_scans"]] == [
        "11111111-1111-4111-8111-111111111111"
    ]

    # Bob only sees his own scan, finding and function.
    bob_body = other_auth_client.get("/api/v1/analytics/summary").json()
    assert bob_body["scans_total"] == 1
    assert bob_body["scans_completed"] == 1
    assert bob_body["findings_total"] == 1
    assert bob_body["findings_by_severity"] == {
        "critical": 1,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    assert bob_body["findings_by_language"] == {"javascript": 1}
    assert bob_body["top_cwes"] == [{"cwe": "CWE-79", "count": 1}]
    assert bob_body["functions_scored"] == 1
    assert bob_body["functions_high_risk"] == 1
    assert [s["id"] for s in bob_body["recent_scans"]] == [str(bob_scan.id)]


def test_analytics_requires_authentication(app) -> None:
    response = TestClient(app).get("/api/v1/analytics/summary")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_analytics_counts_scan_statuses_and_synthesizes_stages(
    auth_client: TestClient, db: Session, auth_user, make_scan
) -> None:
    base = datetime(2026, 12, 27, 10, 0, 0, tzinfo=timezone.utc)
    specs = [
        ("queued", None, 0),
        ("running", None, 40),
        ("completed", None, 100),
        ("partial", None, 100),
        ("failed", "bogus", 100),
        ("completed", None, 100),
    ]
    scans = []
    for index, (status, stage, progress) in enumerate(specs):
        scan = make_scan(
            auth_user,
            status=status,
            stage=stage,
            progress=progress,
            summary={},
            error_message="boom" if status == "failed" else None,
            created_at=base + timedelta(minutes=index),
            completed_at=(
                base + timedelta(minutes=index, seconds=5)
                if status != "running" and status != "queued"
                else None
            ),
        )
        scans.append(scan)

    response = auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200
    body = response.json()
    assert body["scans_total"] == 6
    assert body["scans_completed"] == 2
    assert body["scans_partial"] == 1
    assert body["scans_failed"] == 1
    assert body["scans_in_progress"] == 2  # queued + running

    # Recent scans are newest first, max 5, so the oldest queued scan drops.
    recent = body["recent_scans"]
    assert len(recent) == 5
    assert [item["id"] for item in recent] == [
        str(scans[5].id),
        str(scans[4].id),
        str(scans[3].id),
        str(scans[2].id),
        str(scans[1].id),
    ]
    by_id = {item["id"]: item for item in recent}
    assert by_id[str(scans[5].id)]["stage"] == "done"
    assert by_id[str(scans[5].id)]["status"] == "completed"
    # Invalid stored stage falls back to the status-derived stage.
    assert by_id[str(scans[4].id)]["stage"] == "failed"
    assert by_id[str(scans[4].id)]["error_message"] == "boom"
    assert by_id[str(scans[3].id)]["stage"] == "done"
    assert by_id[str(scans[2].id)]["stage"] == "done"
    assert by_id[str(scans[1].id)]["stage"] == "sast"
    assert by_id[str(scans[1].id)]["progress"] == 40

    # Zero-filled summary for scans with empty stored summary.
    for item in recent:
        summary = item["summary"]
        assert summary["files_total"] == 0
        assert summary["findings_total"] == 0
        assert summary["findings_by_severity"] == {
            "critical": 0,
            "high": 0,
            "medium": 0,
            "low": 0,
            "info": 0,
        }
        assert summary["findings_by_source"] == {"bandit": 0, "semgrep": 0}
        assert summary["functions_by_band"] == {
            "low": 0,
            "medium": 0,
            "high": 0,
        }
        assert summary["graph_mode"] == "lite"
        assert summary["diagnostics"] == []


def test_analytics_recent_scans_tiebreak_by_id_desc(
    auth_client: TestClient, auth_user, make_scan
) -> None:
    created = datetime(2026, 12, 27, 10, 0, 0, tzinfo=timezone.utc)
    low_id = "22222222-2222-4222-8222-222222222221"
    high_id = "22222222-2222-4222-8222-222222222222"
    make_scan(auth_user, scan_id=low_id, status="completed", created_at=created)
    make_scan(auth_user, scan_id=high_id, status="completed", created_at=created)

    response = auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200
    assert [item["id"] for item in response.json()["recent_scans"]] == [
        high_id,
        low_id,
    ]


def test_analytics_top_cwes_limit_and_ordering(
    auth_client: TestClient, db: Session, auth_user, make_scan
) -> None:
    scan = make_scan(auth_user, status="completed", summary={})
    scan_file = add_file(db, scan, "many.py", "python")
    for index in range(12):
        add_finding(
            db,
            scan,
            scan_file,
            cwe=f"CWE-{100 + index}",
            commit=False,
        )
    add_finding(db, scan, scan_file, cwe=None, commit=False)
    add_finding(db, scan, scan_file, cwe="", commit=False)
    db.commit()

    response = auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200
    top = response.json()["top_cwes"]
    assert len(top) == 10
    assert top == [
        {"cwe": f"CWE-{100 + index}", "count": 1} for index in range(10)
    ]


def test_analytics_malformed_summary_falls_back_to_zero_summary(
    auth_client: TestClient, auth_user, make_scan
) -> None:
    make_scan(
        auth_user,
        status="completed",
        stage="done",
        progress=100,
        summary={"files_total": "not-an-int", "graph_mode": "nope"},
    )

    response = auth_client.get("/api/v1/analytics/summary")
    assert response.status_code == 200
    summary = response.json()["recent_scans"][0]["summary"]
    assert summary["files_total"] == 0
    assert summary["graph_mode"] == "lite"
