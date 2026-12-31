"""Report API tests (W7): JSON and printable HTML reports."""

from __future__ import annotations

import json
import shutil
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import settings
from app.reports.builder import (
    ALLOWED_EXTENSIONS,
    FIXTURE_LIMITATION,
    REPORT_STATEMENT,
    STANDARD_LIMITATIONS,
)
from app.reports.normalize import zero_summary_dict
from app.schemas import Finding, FunctionSummary, ModelCard, ScanReport, ScanStatus
from tests.results.helpers import (
    FIXTURE_SCAN_ID,
    FIXTURES_DIR,
    add_file,
    add_finding,
    add_function,
    load_fixture,
    seed_fixture_scan,
)

CANONICAL_FINDING_IDS = [
    "d1000000-0000-4000-8000-000000000001",
    "d1000000-0000-4000-8000-000000000002",
    "d1000000-0000-4000-8000-000000000003",
    "d1000000-0000-4000-8000-000000000004",
    "d1000000-0000-4000-8000-000000000005",
    "d1000000-0000-4000-8000-000000000006",
    "d1000000-0000-4000-8000-000000000007",
    "d1000000-0000-4000-8000-000000000008",
    "d1000000-0000-4000-8000-000000000009",
]
EXPECTED_FUNCTION_IDS = [
    "c1000000-0000-4000-8000-000000000001",
    "c1000000-0000-4000-8000-000000000002",
    "c1000000-0000-4000-8000-000000000004",
    "c1000000-0000-4000-8000-000000000003",
    "c1000000-0000-4000-8000-000000000005",
]

EXPECTED_FIXTURE_LIMITATIONS = [
    *STANDARD_LIMITATIONS,
    FIXTURE_LIMITATION,
]


@pytest.fixture
def fixture_artifacts(monkeypatch, tmp_path: Path) -> Path:
    """Point settings at a temp artifact dir containing the fixture card."""
    artifact_dir = tmp_path / "artifacts"
    artifact_dir.mkdir()
    shutil.copyfile(
        FIXTURES_DIR / "sample-model-card.json",
        artifact_dir / "model-card.json",
    )
    monkeypatch.setattr(settings, "model_artifact_dir", artifact_dir)
    return artifact_dir


@pytest.fixture
def no_artifacts(monkeypatch, tmp_path: Path) -> Path:
    """Point settings at an empty artifact dir (no model card available)."""
    artifact_dir = tmp_path / "empty-artifacts"
    artifact_dir.mkdir()
    monkeypatch.setattr(settings, "model_artifact_dir", artifact_dir)
    return artifact_dir


def _write(artifacts_dir: Path, payload: dict) -> None:
    (artifacts_dir / "model-card.json").write_text(
        json.dumps(payload), encoding="utf-8"
    )


def test_report_queued_and_running_return_409_scan_not_ready(
    auth_client: TestClient, auth_user, make_scan, fixture_artifacts: Path
) -> None:
    for status, stage, progress in [
        ("queued", "queued", 0),
        ("running", "sast", 45),
    ]:
        scan = make_scan(
            auth_user,
            status=status,
            stage=stage,
            progress=progress,
            summary={},
        )
        for query in ["", "?format=json", "?format=html"]:
            response = auth_client.get(f"/api/v1/scans/{scan.id}/report{query}")
            assert response.status_code == 409
            assert response.json() == {
                "error": {
                    "code": "SCAN_NOT_READY",
                    "message": "Scan is not ready yet",
                    "details": None,
                }
            }


@pytest.mark.parametrize("status", ["completed", "partial", "failed"])
def test_report_allows_terminal_statuses(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    no_artifacts: Path,
    status: str,
) -> None:
    scan = seed_fixture_scan(
        db,
        make_scan,
        auth_user,
        scan_id=str(uuid.uuid4()),
        status=status,
        stage="failed" if status == "failed" else "done",
        progress=100,
        summary={},
        include_files=False,
        include_findings=False,
        include_functions=False,
    )
    response = auth_client.get(f"/api/v1/scans/{scan.id}/report")
    assert response.status_code == 200, response.text
    assert response.json()["scan"]["status"] == status


def test_report_json_fixture_matches_frozen_schema_and_content(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    fixture_artifacts: Path,
) -> None:
    seed_fixture_scan(db, make_scan, auth_user, with_graph=True)

    before = datetime.now(timezone.utc) - timedelta(seconds=5)
    response = auth_client.get(f"/api/v1/scans/{FIXTURE_SCAN_ID}/report")
    after = datetime.now(timezone.utc) + timedelta(seconds=5)

    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/json")
    assert response.headers["content-disposition"] == (
        f'attachment; filename="codeguardian-scan-{FIXTURE_SCAN_ID}.json"'
    )

    body = response.json()
    report = ScanReport.model_validate(body)
    assert report.report_version == "1.0"
    assert body["report_version"] == "1.0"
    assert body["generated_at"].endswith("Z")
    generated = datetime.fromisoformat(
        body["generated_at"].replace("Z", "+00:00")
    )
    assert before <= generated <= after

    assert body["scan"] == {
        "id": FIXTURE_SCAN_ID,
        "status": "partial",
        "created_at": "2026-12-27T10:00:00Z",
        "completed_at": "2026-12-27T10:00:09Z",
        "engine_version": "0.1.0",
        "model_version": "cag-gnn-v1",
    }

    scope = body["scope"]
    assert scope["source_kind"] == "files"
    assert [item["id"] for item in scope["files"]] == [
        "a1000000-0000-4000-8000-000000000001",
        "a1000000-0000-4000-8000-000000000002",
        "a1000000-0000-4000-8000-000000000003",
        "a1000000-0000-4000-8000-000000000004",
        "a1000000-0000-4000-8000-000000000005",
    ]
    assert [item["filename"] for item in scope["files"]] == [
        "vulnerable.py",
        "app.js",
        "buffer.c",
        "safe.c",
        "utils.ts",
    ]
    assert [item["language"] for item in scope["files"]] == [
        "python",
        "javascript",
        "c",
        "c",
        "typescript",
    ]
    assert all(len(item["sha256"]) == 64 for item in scope["files"])
    assert scope["limits"] == {
        "max_files": 20,
        "max_total_bytes": 1048576,
        "allowed_extensions": list(ALLOWED_EXTENSIONS),
    }

    fixture_summary = load_fixture("sample-scan-detail.json")["summary"]
    assert body["summary"] == fixture_summary
    assert body["summary"]["graph_mode"] == "full"

    assert [item["id"] for item in body["findings"]] == CANONICAL_FINDING_IDS
    finding_fields = set(Finding.model_fields)
    for item in body["findings"]:
        assert set(item) == finding_fields

    assert [item["id"] for item in body["functions"]] == EXPECTED_FUNCTION_IDS
    function_fields = set(FunctionSummary.model_fields)
    for item in body["functions"]:
        assert set(item) == function_fields
        assert "graph" not in item
    classify = next(
        item
        for item in body["functions"]
        if item["id"] == "c1000000-0000-4000-8000-000000000003"
    )
    assert classify["function_name"] == "classify_buffer"
    assert classify["status"] == "scored"
    assert classify["risk_band"] == "high"
    assert classify["risk_probability"] == pytest.approx(0.8731)
    skipped = next(
        item
        for item in body["functions"]
        if item["id"] == "c1000000-0000-4000-8000-000000000005"
    )
    assert skipped["status"] == "skipped"
    assert skipped["diagnostics"][0]["code"] == "UNSUPPORTED_CONSTRUCT"

    methodology = body["methodology"]
    assert methodology["graph_mode"] == "full"
    assert methodology["builder_version"] == "1.0.0"
    assert methodology["model_version"] == "cag-gnn-v1"
    assert methodology["statement"] == REPORT_STATEMENT
    assert methodology["limitations"] == EXPECTED_FIXTURE_LIMITATIONS
    assert len(methodology["limitations"]) == 4
    fixture_card = load_fixture("sample-model-card.json")
    assert methodology["model_card"] == ModelCard.model_validate(
        fixture_card
    ).model_dump(mode="json")
    assert methodology["model_card"]["citation"]["doi"] == (
        "10.48550/arXiv.1909.03496"
    )


def test_report_real_card_limitations_are_used(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    fixture_artifacts: Path,
) -> None:
    card_payload = load_fixture("sample-model-card.json")
    card_payload.pop("fixture", None)
    card_payload["title"] = "Real CAG-GNN card"
    card_payload["limitations"] = ["Custom limitation one.", "Custom two."]
    _write(fixture_artifacts, card_payload)
    seed_fixture_scan(db, make_scan, auth_user)

    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/report", params={"format": "json"}
    )
    assert response.status_code == 200
    methodology = response.json()["methodology"]
    assert methodology["model_card"]["title"] == "Real CAG-GNN card"
    assert methodology["limitations"] == [
        "Custom limitation one.",
        "Custom two.",
    ]
    assert FIXTURE_LIMITATION not in methodology["limitations"]


def test_report_failed_empty_scan_and_missing_card(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    no_artifacts: Path,
) -> None:
    scan = seed_fixture_scan(
        db,
        make_scan,
        auth_user,
        status="failed",
        stage="failed",
        progress=100,
        summary={},
        error_message="scan failed for test",
        completed_at=None,
        include_files=False,
        include_findings=False,
        include_functions=False,
    )

    response = auth_client.get(f"/api/v1/scans/{scan.id}/report")
    assert response.status_code == 200, response.text
    body = response.json()
    report = ScanReport.model_validate(body)
    assert report.scan.status == ScanStatus.failed
    assert body["scan"]["completed_at"] is None
    assert body["scope"]["source_kind"] == "files"
    assert body["scope"]["files"] == []
    assert body["scope"]["limits"]["allowed_extensions"] == list(
        ALLOWED_EXTENSIONS
    )
    assert body["summary"] == zero_summary_dict()
    assert body["summary"]["graph_mode"] == "lite"
    assert body["findings"] == []
    assert body["functions"] == []
    assert body["methodology"]["graph_mode"] == "lite"
    assert body["methodology"]["model_version"] == "cag-gnn-v1"
    assert body["methodology"]["model_card"] is None
    assert body["methodology"]["limitations"] == list(STANDARD_LIMITATIONS)
    assert body["methodology"]["statement"] == REPORT_STATEMENT

    html = auth_client.get(
        f"/api/v1/scans/{scan.id}/report", params={"format": "html"}
    )
    assert html.status_code == 200
    text = html.text
    assert "No files are recorded for this scan." in text
    assert "No scan-level diagnostics were recorded." in text
    assert "No findings were reported for this scan." in text
    assert "No functions were analysed for this scan." in text
    assert "Model card not available in this deployment." in text
    for limitation in STANDARD_LIMITATIONS:
        assert limitation in text


def test_report_zero_findings_and_functions_with_partial_summary(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    no_artifacts: Path,
) -> None:
    scan = make_scan(
        auth_user,
        status="completed",
        stage="done",
        progress=100,
        summary={"files_total": 1},
        model_version=None,
    )
    add_file(db, scan, "only.py", "python")

    response = auth_client.get(f"/api/v1/scans/{scan.id}/report")
    assert response.status_code == 200, response.text
    body = response.json()
    ScanReport.model_validate(body)
    assert body["scan"]["model_version"] is None
    assert body["methodology"]["model_version"] is None
    assert [item["filename"] for item in body["scope"]["files"]] == ["only.py"]
    assert body["findings"] == []
    assert body["functions"] == []
    summary = body["summary"]
    assert summary["files_total"] == 1
    assert summary["files_scanned"] == 0
    assert summary["findings_total"] == 0
    assert summary["findings_by_severity"] == {
        "critical": 0,
        "high": 0,
        "medium": 0,
        "low": 0,
        "info": 0,
    }
    assert summary["findings_by_source"] == {"bandit": 0, "semgrep": 0}
    assert summary["findings_by_language"] == {}
    assert summary["top_cwes"] == []
    assert summary["functions_by_band"] == {
        "low": 0,
        "medium": 0,
        "high": 0,
    }
    assert summary["findings_capped"] is False
    assert summary["graph_mode"] == "lite"
    assert summary["diagnostics"] == []


def test_report_graph_mode_fallback_and_invalid_summary(
    auth_client: TestClient,
    auth_user,
    make_scan,
    no_artifacts: Path,
) -> None:
    fallback_scan = make_scan(
        auth_user,
        status="completed",
        summary={"files_total": 3, "graph_mode": "invalid-mode"},
    )
    fallback = auth_client.get(f"/api/v1/scans/{fallback_scan.id}/report")
    assert fallback.status_code == 200
    assert fallback.json()["summary"]["graph_mode"] == "lite"
    assert fallback.json()["summary"]["files_total"] == 3
    assert fallback.json()["methodology"]["graph_mode"] == "lite"

    broken_scan = make_scan(
        auth_user,
        status="completed",
        summary={"files_total": "not-an-int", "graph_mode": "full"},
    )
    broken = auth_client.get(f"/api/v1/scans/{broken_scan.id}/report")
    assert broken.status_code == 200
    assert broken.json()["summary"] == zero_summary_dict()
    assert broken.json()["methodology"]["graph_mode"] == "lite"


def test_report_html_fixture_sections_self_contained_and_print_css(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    fixture_artifacts: Path,
) -> None:
    seed_fixture_scan(db, make_scan, auth_user, with_graph=True)

    response = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/report", params={"format": "html"}
    )
    assert response.status_code == 200, response.text
    content_type = response.headers["content-type"].lower()
    assert content_type.startswith("text/html")
    assert "charset=utf-8" in content_type
    assert response.headers["content-disposition"] == "inline"

    html = response.text
    lower = html.lower()
    assert "<!doctype html>" in lower
    assert '<html lang="en">' in lower
    assert "Scope &amp; limits" in html
    assert "Summary" in html
    assert "Diagnostics" in html
    assert "Findings (9)" in html
    assert "Function risks (5)" in html
    assert "Methodology &amp; limitations" in html
    assert "@media print" in html
    assert "background: #ffffff" in html
    assert "overflow-wrap: anywhere" in html

    # Self-contained: no scripts, stylesheets, imports or external sources.
    for forbidden in ("<script", "<link", "@import", "src=", "url("):
        assert forbidden not in lower

    # Fixture content and methodology are present.
    assert FIXTURE_SCAN_ID in html
    assert "FIXTURE PLACEHOLDER" in html
    assert "Devign" in html
    assert "10.48550/arXiv.1909.03496" in html
    assert REPORT_STATEMENT in html
    for limitation in EXPECTED_FIXTURE_LIMITATIONS:
        assert limitation in html
    assert "UNSUPPORTED_CONSTRUCT" in html
    assert "Function skipped: unsupported construct goto" in html
    assert "Dynamic code execution via eval" in html
    assert "buffer.c" in html
    assert "classify_buffer" in html
    assert "0.873" in html
    assert ".py, .js, .jsx, .ts, .tsx, .c, .h, .cpp, .cc, .cxx, .hpp" in html


def test_report_html_allows_only_same_origin_framing(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    fixture_artifacts: Path,
    app,
) -> None:
    """The SPA prints the report from a hidden same-origin iframe."""
    seed_fixture_scan(db, make_scan, auth_user, with_graph=True)

    html = auth_client.get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/report", params={"format": "html"}
    )
    assert html.status_code == 200
    assert "frame-ancestors 'self'" in html.headers["content-security-policy"]
    assert "frame-ancestors 'none'" not in html.headers["content-security-policy"]
    assert html.headers["x-frame-options"] == "SAMEORIGIN"
    assert html.headers["x-content-type-options"] == "nosniff"

    json_report = auth_client.get(f"/api/v1/scans/{FIXTURE_SCAN_ID}/report")
    assert json_report.status_code == 200
    assert "frame-ancestors 'none'" in json_report.headers["content-security-policy"]
    assert json_report.headers["x-frame-options"] == "DENY"

    # Errors keep the strict framing policy even on the HTML report URL.
    unauthenticated = TestClient(app).get(
        f"/api/v1/scans/{FIXTURE_SCAN_ID}/report", params={"format": "html"}
    )
    assert unauthenticated.status_code == 401
    assert (
        "frame-ancestors 'none'" in unauthenticated.headers["content-security-policy"]
    )
    assert unauthenticated.headers["x-frame-options"] == "DENY"


def test_report_html_escapes_untrusted_text(
    auth_client: TestClient,
    db: Session,
    auth_user,
    make_scan,
    fixture_artifacts: Path,
) -> None:
    card_payload = load_fixture("sample-model-card.json")
    card_payload["title"] = "<script>alert('card')</script>"
    card_payload["summary"] = "<img src=x onerror=alert('summary')>"
    card_payload["limitations"] = ["<svg onload=alert('lim')>"]
    _write(fixture_artifacts, card_payload)

    long_token = "L" * 2500
    scan = make_scan(
        auth_user,
        status="completed",
        stage="done",
        progress=100,
        summary={
            "files_total": 1,
            "graph_mode": "full",
            "diagnostics": [
                {
                    "code": "D1",
                    "severity": "warning",
                    "stage": "sast",
                    "message": "<script>alert('diag')</script>",
                    "filename": "<img src=x onerror=alert('diagfile')>",
                }
            ],
        },
    )
    scan_file = add_file(
        db, scan, "<script>alert('file')</script>.py", "python"
    )
    add_finding(
        db,
        scan,
        scan_file,
        source="bandit",
        title="<img src=x onerror=alert('title')>",
        message="<script>alert('message')</script>",
        explanation="</dd><script>alert('explanation')</script>",
        remediation="<b onmouseover=alert('remediation')>fix</b>",
        evidence="</pre><script>alert('evidence')</script>",
        rule_id="<svg onload=alert('rule')>",
        cwe="CWE-79<script>",
        commit=False,
    )
    add_finding(
        db,
        scan,
        scan_file,
        source="bandit",
        title="Long token",
        message=long_token,
        start_line=2,
        commit=False,
    )
    add_function(
        db,
        scan,
        scan_file,
        function_name="<b>evil_fn</b>",
        status="scored",
        risk_probability=0.5,
        risk_band="medium",
        top_nodes=[
            {
                "node_id": "n1",
                "attention": 0.5,
                "kind": "call",
                "text": "<script>alert('node')</script>",
                "start_line": 1,
                "end_line": 1,
            }
        ],
        diagnostics=[
            {
                "code": "D2",
                "severity": "warning",
                "stage": "cag",
                "message": "<script>alert('fndiag')</script>",
            }
        ],
        model_version="<em>model</em>",
        commit=False,
    )
    db.commit()

    response = auth_client.get(
        f"/api/v1/scans/{scan.id}/report", params={"format": "html"}
    )
    assert response.status_code == 200, response.text
    html = response.text
    lowered = html.lower()

    for raw in [
        "<script>alert",
        "<img src=x",
        "<svg onload",
        "<b onmouseover",
        "<b>evil_fn</b>",
        "<em>model</em>",
        "</pre><script",
        "</dd><script",
    ]:
        assert raw not in lowered, raw
        assert raw not in html, raw

    for escaped in [
        "&lt;script&gt;alert(&#39;file&#39;)&lt;/script&gt;",
        "&lt;img src=x onerror=alert(&#39;title&#39;)&gt;",
        "&lt;svg onload=alert(&#39;rule&#39;)&gt;",
        "&lt;b&gt;evil_fn&lt;/b&gt;",
        "&lt;em&gt;model&lt;/em&gt;",
        "&lt;script&gt;alert(&#39;diag&#39;)&lt;/script&gt;",
        "&lt;script&gt;alert(&#39;card&#39;)&lt;/script&gt;",
    ]:
        assert escaped in html, escaped

    # Long unbroken text is preserved without truncation; CSS wraps it.
    assert long_token in html
    assert "overflow-wrap: anywhere" in html


def test_report_invalid_format_returns_422(
    auth_client: TestClient, db: Session, auth_user, make_scan, no_artifacts: Path
) -> None:
    scan = seed_fixture_scan(
        db,
        make_scan,
        auth_user,
        summary={},
        include_files=False,
        include_findings=False,
        include_functions=False,
    )
    for value in ["xml", "JSON", ""]:
        response = auth_client.get(
            f"/api/v1/scans/{scan.id}/report", params={"format": value}
        )
        assert response.status_code == 422
        assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_report_ownership_and_authentication(
    app,
    db: Session,
    auth_user,
    auth_client: TestClient,
    other_auth_client: TestClient,
    make_scan,
    no_artifacts: Path,
) -> None:
    foreign_scan = seed_fixture_scan(
        db,
        make_scan,
        other_auth_client.user,
        scan_id=str(uuid.uuid4()),
        summary={},
        include_files=False,
        include_findings=False,
        include_functions=False,
    )
    own_scan = seed_fixture_scan(
        db,
        make_scan,
        auth_user,
        summary={},
        include_files=False,
        include_findings=False,
        include_functions=False,
    )

    for query in ["", "?format=html"]:
        foreign = auth_client.get(
            f"/api/v1/scans/{foreign_scan.id}/report{query}"
        )
        assert foreign.status_code == 404
        assert foreign.json() == {
            "error": {
                "code": "NOT_FOUND",
                "message": "Scan not found",
                "details": None,
            }
        }
        malformed = auth_client.get(f"/api/v1/scans/not-a-uuid/report{query}")
        assert malformed.status_code == 404
        missing = auth_client.get(f"/api/v1/scans/{uuid.uuid4()}/report{query}")
        assert missing.status_code == 404

    unauthenticated = TestClient(app)
    for query in ["", "?format=html"]:
        response = unauthenticated.get(
            f"/api/v1/scans/{own_scan.id}/report{query}"
        )
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"
