"""W0 smoke tests: app factory, error envelopes, contract schemas, fixtures, stubs.

These tests only exercise the W0 foundation. Later workstreams replace the
placeholders and add their own tests under ``backend/tests/<area>/``.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel, TypeAdapter
from sqlalchemy import String

from app.analysis.cag import CAG_BUILDER_VERSION, CAG_SCHEMA_VERSION, analyze_cpp_files
from app.analysis.ml import ModelUnavailable, artifact_status, load_scorer
from app.analysis.sast import run_sast
from app.main import create_app, error_envelope
from app.schemas import (
    AnalyticsSummary,
    EdgeType,
    Finding,
    FindingSource,
    FunctionList,
    FunctionGraph,
    FunctionStatus,
    GraphMode,
    HealthResponse,
    Language,
    ModelCard,
    NodeKind,
    Page,
    RiskBand,
    ScanAccepted,
    ScanDetail,
    ScanListItem,
    ScanReport,
    ScanStatus,
    ScanSummary,
    Severity,
    SourceKind,
    UtcDatetime,
)
from app.worker import worker as worker_module
from app import models

REPO_ROOT = Path(__file__).resolve().parents[3]
FIXTURES_DIR = REPO_ROOT / "fixtures"
SAMPLE_PROJECT_DIR = FIXTURES_DIR / "sample-project"

SCAN_ID = "11111111-1111-4111-8111-111111111111"

SEVERITY_RANK = {severity.value: rank for rank, severity in enumerate(Severity)}

EXPECTED_SAMPLE_FILES = {
    "vulnerable.py": ("python", Language.python),
    "app.js": ("javascript", Language.javascript),
    "buffer.c": ("c", Language.c),
    "safe.c": ("c", Language.c),
    "utils.ts": ("typescript", Language.typescript),
}


def load_fixture(name: str) -> Any:
    with (FIXTURES_DIR / name).open(encoding="utf-8") as handle:
        return json.load(handle)


def fixture_model(name: str, model: type[BaseModel] | Any) -> Any:
    raw = load_fixture(name)
    if isinstance(model, type) and issubclass(model, BaseModel):
        return model.model_validate(raw)
    adapter = TypeAdapter(model)
    return adapter.validate_python(raw)


# ---------------------------------------------------------------------------
# App factory, routes, health and error envelope
# ---------------------------------------------------------------------------


EXPECTED_ROUTES = {
    ("GET", "/api/v1/health"),
    ("POST", "/api/v1/auth/register"),
    ("POST", "/api/v1/auth/login"),
    ("POST", "/api/v1/auth/logout"),
    ("GET", "/api/v1/auth/me"),
    ("POST", "/api/v1/scans"),
    ("GET", "/api/v1/scans"),
    ("GET", "/api/v1/scans/{scan_id}"),
    ("DELETE", "/api/v1/scans/{scan_id}"),
    ("GET", "/api/v1/scans/{scan_id}/files"),
    ("GET", "/api/v1/scans/{scan_id}/findings"),
    ("GET", "/api/v1/scans/{scan_id}/functions"),
    ("GET", "/api/v1/scans/{scan_id}/functions/{function_id}/graph"),
    ("GET", "/api/v1/scans/{scan_id}/report"),
    ("GET", "/api/v1/analytics/summary"),
    ("GET", "/api/v1/meta/model-card"),
}


def test_create_app_registers_every_contract_route() -> None:
    application = create_app()
    # FastAPI 0.169 keeps included routers lazy, so app.routes is not flat.
    # The generated OpenAPI document is the version-stable view of every route.
    registered: set[tuple[str, str]] = set()
    for path, operations in application.openapi()["paths"].items():
        for method in operations:
            registered.add((method.upper(), path))

    assert EXPECTED_ROUTES <= registered


def test_health_returns_truthful_health_response() -> None:
    """W1 replaced the placeholder health body with real probes.

    Probes depend on the machine (DB reachable, tools installed, W3 worker,
    W6 model artifact), so this smoke test asserts the frozen contract shape
    and the truthfulness invariant rather than a fixed environment snapshot.
    """
    client = TestClient(create_app())
    response = client.get("/api/v1/health")

    assert response.status_code == 200
    body = response.json()
    parsed = HealthResponse.model_validate(body)

    checks = (
        parsed.checks.database,
        parsed.checks.worker,
        parsed.checks.model,
        parsed.checks.semgrep,
        parsed.checks.bandit,
    )
    assert all(isinstance(check.ok, bool) for check in checks)
    expected_status = "ok" if all(check.ok for check in checks) else "degraded"
    assert parsed.status == expected_status

    # Probe details must never leak credentials or connection strings.
    serialized = json.dumps(body)
    assert "codeguardian:codeguardian" not in serialized
    assert "postgresql" not in serialized.lower()


def assert_error_envelope(
    response: Any, status_code: int, code: str, message: str | None = None
) -> dict[str, Any]:
    assert response.status_code == status_code, response.text
    assert response.headers["content-type"].startswith("application/json")
    body = response.json()
    assert set(body) == {"error"}
    error = body["error"]
    assert set(error) == {"code", "message", "details"}
    assert error["code"] == code
    assert isinstance(error["message"], str) and error["message"]
    if message is not None:
        assert error["message"] == message
    assert error["details"] is None or isinstance(error["details"], dict)
    return body


def test_unknown_api_path_returns_404_not_found_envelope() -> None:
    client = TestClient(create_app())
    response = client.get("/api/v1/does-not-exist")
    assert_error_envelope(response, 404, "NOT_FOUND")


def test_error_envelope_helper_matches_contract_shape() -> None:
    assert error_envelope("CONFLICT", "Already exists", {"field": "email"}) == {
        "error": {
            "code": "CONFLICT",
            "message": "Already exists",
            "details": {"field": "email"},
        }
    }


def test_scan_routes_are_implemented_not_placeholders() -> None:
    """W3 replaced the five scan 501 placeholders with real routes."""
    client = TestClient(create_app())
    scan_path = f"/api/v1/scans/{SCAN_ID}"

    # Anonymous requests reach the real auth guard instead of the W0 placeholder.
    for method, path in (
        ("POST", "/api/v1/scans"),
        ("GET", "/api/v1/scans"),
        ("GET", scan_path),
        ("DELETE", scan_path),
        ("GET", f"{scan_path}/files"),
    ):
        response = client.request(method, path)
        assert response.status_code == 401, (method, path)
        assert response.json()["error"]["code"] == "UNAUTHENTICATED", (method, path)


def test_results_report_analytics_and_meta_routes_are_implemented() -> None:
    """W7 replaced the final 501 placeholders with real routes."""
    client = TestClient(create_app())
    scan_path = f"/api/v1/scans/{SCAN_ID}"

    for path in (
        f"{scan_path}/findings",
        f"{scan_path}/functions",
        f"{scan_path}/functions/function-1/graph",
        f"{scan_path}/report",
        "/api/v1/analytics/summary",
    ):
        response = client.get(path)
        assert response.status_code == 401, path
        assert response.json()["error"]["code"] == "UNAUTHENTICATED", path

    # The model card metadata is public by contract.
    response = client.get("/api/v1/meta/model-card")
    assert response.status_code == 200, response.text
    assert "available" in response.json()


def test_auth_routes_are_implemented_not_placeholders() -> None:
    """W2 replaced the four auth 501 placeholders with real routes."""
    client = TestClient(create_app())

    for path in ("/api/v1/auth/register", "/api/v1/auth/login"):
        response = client.post(path, json={})
        assert response.status_code == 422, path
        assert response.json()["error"]["code"] == "VALIDATION_ERROR", path

    anonymous_me = client.get("/api/v1/auth/me")
    assert anonymous_me.status_code == 401
    assert anonymous_me.json()["error"]["code"] == "UNAUTHENTICATED"
    assert anonymous_me.json()["error"]["message"] == "Authentication required"

    anonymous_logout = client.post("/api/v1/auth/logout")
    assert anonymous_logout.status_code == 401
    assert anonymous_logout.json()["error"]["code"] == "UNAUTHENTICATED"


def test_method_not_allowed_uses_error_envelope() -> None:
    client = TestClient(create_app())
    response = client.put("/api/v1/health")
    assert_error_envelope(response, 405, "VALIDATION_ERROR")


def test_unhandled_exception_returns_500_envelope_without_leaking_details() -> None:
    application: FastAPI = create_app()

    @application.get("/api/v1/_boom")
    def boom() -> None:
        raise RuntimeError("secret internal detail")

    client = TestClient(application, raise_server_exceptions=False)
    response = client.get("/api/v1/_boom")
    body = assert_error_envelope(
        response, 500, "INTERNAL_ERROR", "Internal server error"
    )
    assert "secret internal detail" not in json.dumps(body)


# ---------------------------------------------------------------------------
# Schemas and UTC serialization
# ---------------------------------------------------------------------------


def test_utc_datetime_parses_offsets_and_serializes_with_z() -> None:
    adapter = TypeAdapter(UtcDatetime)
    utc_value = adapter.validate_python("2026-12-27T10:00:00Z")
    offset_value = adapter.validate_python("2026-12-27T12:00:00+02:00")
    naive_value = adapter.validate_python("2026-12-27T10:00:00")

    assert adapter.dump_json(utc_value) == b'"2026-12-27T10:00:00Z"'
    assert adapter.dump_json(offset_value) == b'"2026-12-27T10:00:00Z"'
    assert adapter.dump_json(naive_value) == b'"2026-12-27T10:00:00Z"'

    accepted = ScanAccepted(id=SCAN_ID, status="queued", created_at="2026-12-27T10:00:00Z")
    assert accepted.model_dump(mode="json")["created_at"] == "2026-12-27T10:00:00Z"


def test_zero_filled_summary_map_validators_reject_missing_keys() -> None:
    summary = fixture_model("sample-scan.json", ScanListItem).summary.model_dump(
        mode="json"
    )

    for field, missing_key in (
        ("findings_by_severity", "info"),
        ("findings_by_source", "semgrep"),
        ("functions_by_band", "high"),
    ):
        broken = dict(summary)
        broken[field] = {
            key: value for key, value in summary[field].items() if key != missing_key
        }
        with pytest.raises(Exception):
            ScanSummary.model_validate(broken)


# ---------------------------------------------------------------------------
# Fixtures validate against every contract schema
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("filename", "expected_model"),
    [
        ("sample-scan.json", ScanListItem),
        ("sample-scan-detail.json", ScanDetail),
        ("sample-findings.json", Page[Finding]),
        ("sample-functions.json", FunctionList),
        ("sample-graph.json", FunctionGraph),
        ("sample-report.json", ScanReport),
        ("sample-model-card.json", ModelCard),
        ("sample-analytics.json", AnalyticsSummary),
    ],
)
def test_every_json_fixture_validates_against_pydantic_schema(
    filename: str, expected_model: Any
) -> None:
    path = FIXTURES_DIR / filename
    assert path.is_file(), f"missing fixture {filename}"
    fixture_model(filename, expected_model)


def test_model_card_fixture_carries_marker_and_is_embedded_in_report() -> None:
    raw = load_fixture("sample-model-card.json")
    assert raw["fixture"] is True
    model_card = ModelCard.model_validate(raw)
    assert model_card.schema_version == "model-card-1"
    assert model_card.evaluation.split == "test"
    assert "FIXTURE" in model_card.title
    assert model_card.evaluation.metrics.accuracy == 0.1234
    matrix = model_card.evaluation.metrics.confusion_matrix
    assert matrix.tn + matrix.fp + matrix.fn + matrix.tp == model_card.dataset.counts.test
    assert {kind.value for kind in NodeKind} <= {k.value for k in model_card.graph.node_kinds}
    assert [kind.value for kind in model_card.graph.node_kinds] == [
        kind.value for kind in NodeKind
    ]
    assert [edge.value for edge in model_card.graph.edge_types] == [
        edge.value for edge in EdgeType
    ]

    report_raw = load_fixture("sample-report.json")
    assert "fixture" not in report_raw
    report = ScanReport.model_validate(report_raw)
    assert report.methodology.model_card is not None
    assert report.methodology.model_card.model_dump() == model_card.model_dump()


# ---------------------------------------------------------------------------
# Fixture coherence: scan + sample project files
# ---------------------------------------------------------------------------


def test_scan_fixtures_agree_with_sample_project_and_each_other() -> None:
    scan = fixture_model("sample-scan.json", ScanListItem)
    detail = fixture_model("sample-scan-detail.json", ScanDetail)

    assert scan.id == detail.id == SCAN_ID
    assert scan.status == ScanStatus.partial
    assert detail.status == ScanStatus.partial
    assert detail.stage == "done"
    assert detail.progress == 100
    assert detail.source_kind == SourceKind.files
    assert detail.completed_at is not None
    assert detail.started_at is not None
    assert detail.created_at <= detail.started_at <= detail.completed_at
    assert detail.error_message is None
    assert detail.engine_version == "0.1.0"
    assert detail.model_version == "cag-gnn-v1"

    detail_without_extras = detail.model_dump(
        mode="json", exclude={"engine_version", "model_version", "files"}
    )
    assert detail_without_extras == scan.model_dump(mode="json")

    disk_files = sorted(
        p.name for p in SAMPLE_PROJECT_DIR.iterdir() if p.is_file()
    )
    assert sorted(EXPECTED_SAMPLE_FILES) == disk_files
    assert len(detail.files) == len(disk_files)
    assert len({info.id for info in detail.files}) == len(detail.files)

    for info in detail.files:
        expected_language_key, expected_language = EXPECTED_SAMPLE_FILES[info.filename]
        raw = (SAMPLE_PROJECT_DIR / info.filename).read_bytes()
        assert info.language == expected_language
        assert expected_language_key == info.language.value
        assert info.size_bytes == len(raw)
        assert info.sha256 == hashlib.sha256(raw).hexdigest()
        assert len(info.sha256) == 64
        # UTF-8 text only, no NUL bytes, so the file is eligible for scanning.
        assert b"\x00" not in raw
        raw.decode("utf-8")

    assert detail.summary.files_total == len(detail.files) == 5
    assert detail.summary.files_scanned == 5
    assert detail.summary.files_skipped == 0
    assert detail.summary.graph_mode == GraphMode.full
    assert detail.summary.findings_capped is False
    assert all(
        diagnostic.severity not in {"warning", "error"}
        for diagnostic in detail.summary.diagnostics
    )
    # Terminal status is partial because one function is skipped (see functions test).
    assert detail.status == ScanStatus.partial


# ---------------------------------------------------------------------------
# Fixture coherence: findings and summary counts
# ---------------------------------------------------------------------------


def _computed_top_cwes(findings: list[Finding]) -> list[dict[str, Any]]:
    counts: dict[str, int] = {}
    for finding in findings:
        if finding.cwe is not None:
            counts[finding.cwe] = counts.get(finding.cwe, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:10]
    return [{"cwe": cwe, "count": count} for cwe, count in ordered]


def test_findings_fixture_is_ordered_and_matches_summary() -> None:
    page = fixture_model("sample-findings.json", Page[Finding])
    scan = fixture_model("sample-scan-detail.json", ScanDetail)
    summary = scan.summary
    findings = page.items

    assert page.total == len(findings) == 9
    assert page.offset == 0
    assert 1 <= page.limit <= 100
    assert summary.findings_total == len(findings)
    assert len({f.id for f in findings}) == len(findings)

    expected_order = sorted(
        findings,
        key=lambda f: (
            SEVERITY_RANK[f.severity.value],
            f.start_line if f.start_line is not None else 0,
            f.filename,
        ),
    )
    assert [f.id for f in findings] == [f.id for f in expected_order]

    file_by_name = {info.filename: info for info in scan.files}
    for finding in findings:
        assert finding.scan_id == scan.id
        assert finding.filename in file_by_name
        info = file_by_name[finding.filename]
        assert finding.file_id == info.id
        assert finding.language == info.language
        for field in ("title", "message", "explanation", "remediation", "rule_id"):
            assert getattr(finding, field).strip()
        assert finding.start_line is not None and 1 <= finding.start_line <= 100
        lines = (SAMPLE_PROJECT_DIR / finding.filename).read_text(encoding="utf-8").splitlines()
        assert 1 <= finding.start_line <= len(lines)
        assert finding.evidence == lines[finding.start_line - 1]

    expected_severity = {sev.value: 0 for sev in Severity}
    expected_source = {src.value: 0 for src in FindingSource}
    expected_language: dict[str, int] = {}
    for finding in findings:
        expected_severity[finding.severity.value] += 1
        expected_source[finding.source.value] += 1
        expected_language[finding.language.value] = (
            expected_language.get(finding.language.value, 0) + 1
        )

    assert {k: summary.findings_by_severity[k] for k in expected_severity} == expected_severity
    assert {k: summary.findings_by_source[k] for k in expected_source} == expected_source
    assert dict(summary.findings_by_language) == expected_language
    assert [c.model_dump() for c in summary.top_cwes] == _computed_top_cwes(findings)


# ---------------------------------------------------------------------------
# Fixture coherence: functions and summary counts
# ---------------------------------------------------------------------------


def test_functions_fixture_is_ordered_and_matches_summary() -> None:
    listing = fixture_model("sample-functions.json", FunctionList)
    scan = fixture_model("sample-scan-detail.json", ScanDetail)
    summary = scan.summary
    functions = listing.items

    assert listing.total == len(functions) == 5
    assert len({fn.id for fn in functions}) == len(functions)
    assert [fn.id for fn in functions] == [
        fn.id for fn in sorted(functions, key=lambda fn: (fn.start_line, fn.filename))
    ]
    assert summary.functions_total == len(functions)

    file_by_name = {info.filename: info for info in scan.files}
    status_counts = {status.value: 0 for status in FunctionStatus}
    band_counts = {band.value: 0 for band in RiskBand}

    for fn in functions:
        assert fn.scan_id == scan.id
        assert fn.filename in file_by_name
        assert fn.file_id == file_by_name[fn.filename].id
        assert 1 <= fn.start_line <= fn.end_line
        status_counts[fn.status.value] += 1
        assert len(fn.top_nodes) <= 10

        if fn.status == FunctionStatus.scored:
            assert fn.risk_probability is not None
            assert 0.0 <= fn.risk_probability <= 1.0
            assert fn.risk_band is not None
            band_counts[fn.risk_band.value] += 1
            assert fn.model_version == scan.model_version
            assert fn.top_nodes, "scored functions include top attention nodes"
            assert [n.attention for n in fn.top_nodes] == sorted(
                (n.attention for n in fn.top_nodes), reverse=True
            )
        else:
            assert fn.risk_probability is None
            assert fn.risk_band is None
            assert fn.model_version is None
            assert fn.top_nodes == []
            assert fn.diagnostics, "non-scored functions report a diagnostic"

    assert summary.functions_scored == status_counts["scored"] == 4
    assert summary.functions_skipped == status_counts["skipped"] == 1
    assert summary.functions_failed == status_counts["failed"] == 0
    assert {k: summary.functions_by_band[k] for k in band_counts} == band_counts
    assert set(band_counts) == {band.value for band in RiskBand}
    assert all(count > 0 for count in band_counts.values()), "fixture covers every band"

    skipped = [fn for fn in functions if fn.status == FunctionStatus.skipped]
    assert len(skipped) == 1
    assert skipped[0].function_name == "cleanup_example"
    diagnostic = skipped[0].diagnostics[0]
    assert diagnostic.code == "UNSUPPORTED_CONSTRUCT"
    assert diagnostic.severity == "warning"
    assert diagnostic.stage == "cag"
    assert diagnostic.function_name == "cleanup_example"
    # One skipped function with a warning diagnostic makes the scan partial.
    assert scan.status == ScanStatus.partial


# ---------------------------------------------------------------------------
# Fixture coherence: CAG graph
# ---------------------------------------------------------------------------


def test_graph_fixture_covers_all_kinds_edges_and_attention() -> None:
    graph_fixture = fixture_model("sample-graph.json", FunctionGraph)
    listing = fixture_model("sample-functions.json", FunctionList)
    scan = fixture_model("sample-scan-detail.json", ScanDetail)
    model_card = fixture_model("sample-model-card.json", ModelCard)

    function = graph_fixture.function
    graph = graph_fixture.graph
    assert graph is not None, "sample graph belongs to a scored function"

    stored_function = next(fn for fn in listing.items if fn.id == function.id)
    assert function == stored_function
    assert function.status == FunctionStatus.scored
    assert function.function_name == "classify_buffer"
    assert function.filename == "buffer.c"

    assert graph.schema_version == "cag-json-1"
    assert CAG_SCHEMA_VERSION == "cag-json-1"
    assert graph.mode == scan.summary.graph_mode == GraphMode.full
    # W5 replaced the W0 CAG stub (0.0.0) with the real builder at 1.0.0.
    assert graph.builder_version == model_card.graph.builder_version == "1.0.0"
    assert CAG_BUILDER_VERSION == "1.0.0"
    assert graph.warnings == []

    nodes = graph.nodes
    edges = graph.edges
    node_by_id = {node.id: node for node in nodes}
    assert len(node_by_id) == len(nodes) == 13

    kinds_present = {node.kind for node in nodes}
    assert kinds_present == set(NodeKind)

    edge_types_present = {edge.type for edge in edges}
    assert edge_types_present == set(EdgeType)

    for edge in edges:
        assert edge.source in node_by_id, f"dangling edge source {edge.source}"
        assert edge.target in node_by_id, f"dangling edge target {edge.target}"

    expected_edge_counts = {edge_type.value: 0 for edge_type in EdgeType}
    for edge in edges:
        expected_edge_counts[edge.type.value] += 1
    assert {k: graph.stats.edge_counts[k] for k in expected_edge_counts} == (
        expected_edge_counts
    )
    assert all(count > 0 for count in expected_edge_counts.values())
    assert graph.stats.node_count == len(nodes)
    assert graph.stats.total_edges == len(edges)

    for node in nodes:
        assert node.tokens, f"node {node.id} has tokens"
        assert node.attention is not None, f"node {node.id} has attention (scored)"
        assert 0.0 <= node.attention <= 1.0
        if node.kind in {NodeKind.entry, NodeKind.exit}:
            assert node.is_synthetic is True
        if node.kind in {NodeKind.if_, NodeKind.loop, NodeKind.switch}:
            assert node.is_synthetic is False
            assert node.start_line is not None

    attention_total = sum(node.attention or 0.0 for node in nodes)
    assert attention_total == pytest.approx(1.0, abs=1e-6)

    top_nodes = function.top_nodes
    assert 1 <= len(top_nodes) <= 4
    top_attention = []
    for top in top_nodes:
        node = node_by_id[top.node_id]
        assert top.kind == node.kind
        assert top.text == node.text
        assert top.start_line == node.start_line
        assert top.end_line == node.end_line
        assert top.attention == pytest.approx(node.attention or 0.0)
        top_attention.append(top.attention)
    assert top_attention == sorted(top_attention, reverse=True)
    highest_node = max(nodes, key=lambda node: node.attention or 0.0)
    assert top_nodes[0].node_id == highest_node.id


# ---------------------------------------------------------------------------
# Fixture coherence: report and analytics
# ---------------------------------------------------------------------------


def test_report_fixture_matches_scan_findings_functions_and_model_card() -> None:
    report = fixture_model("sample-report.json", ScanReport)
    detail = fixture_model("sample-scan-detail.json", ScanDetail)
    findings_page = fixture_model("sample-findings.json", Page[Finding])
    function_list = fixture_model("sample-functions.json", FunctionList)
    model_card = fixture_model("sample-model-card.json", ModelCard)

    assert report.report_version == "1.0"
    assert report.generated_at >= detail.completed_at

    assert report.scan.id == detail.id
    assert report.scan.status == detail.status
    assert report.scan.created_at == detail.created_at
    assert report.scan.completed_at == detail.completed_at
    assert report.scan.engine_version == detail.engine_version
    assert report.scan.model_version == detail.model_version

    assert report.scope.source_kind == detail.source_kind
    assert report.scope.files == detail.files
    assert report.scope.limits.max_files == 20
    assert report.scope.limits.max_total_bytes == 1_048_576
    for info in detail.files:
        suffix = Path(info.filename).suffix
        assert suffix in report.scope.limits.allowed_extensions

    assert report.summary.model_dump() == detail.summary.model_dump()
    assert [f.model_dump() for f in report.findings] == [
        f.model_dump() for f in findings_page.items
    ]
    assert [fn.model_dump() for fn in report.functions] == [
        fn.model_dump() for fn in function_list.items
    ]

    methodology = report.methodology
    assert methodology.graph_mode == report.summary.graph_mode
    assert methodology.builder_version == model_card.graph.builder_version
    assert methodology.model_version == detail.model_version
    assert methodology.model_card is not None
    assert methodology.model_card.model_dump() == model_card.model_dump()
    assert methodology.statement.strip()
    assert methodology.limitations, "report discloses limitations"
    assert "skipped" in methodology.statement.lower()


def test_analytics_fixture_matches_single_sample_scan() -> None:
    analytics = fixture_model("sample-analytics.json", AnalyticsSummary)
    scan = fixture_model("sample-scan.json", ScanListItem)

    assert analytics.scans_total == 1
    assert analytics.scans_partial == 1
    assert analytics.scans_completed == 0
    assert analytics.scans_failed == 0
    assert analytics.scans_in_progress == 0
    assert (
        analytics.scans_completed
        + analytics.scans_partial
        + analytics.scans_failed
        + analytics.scans_in_progress
        == analytics.scans_total
    )

    assert analytics.findings_total == scan.summary.findings_total == 9
    assert analytics.findings_by_severity == scan.summary.findings_by_severity
    assert analytics.findings_by_language == scan.summary.findings_by_language
    assert [c.model_dump() for c in analytics.top_cwes] == [
        c.model_dump() for c in scan.summary.top_cwes
    ]
    assert analytics.functions_scored == scan.summary.functions_scored == 4
    assert analytics.functions_high_risk == scan.summary.functions_by_band["high"] == 1
    assert len(analytics.recent_scans) == 1
    assert analytics.recent_scans[0].model_dump() == scan.model_dump()


# ---------------------------------------------------------------------------
# ORM models and W0 stubs
# ---------------------------------------------------------------------------


def test_orm_models_expose_contract_tables_columns_and_enums() -> None:
    tables = models.Base.metadata.tables
    assert set(tables) == {
        "users",
        "scans",
        "scan_files",
        "findings",
        "function_analyses",
    }
    expected_columns = {
        "users": {
            "id", "email", "password_hash", "display_name", "created_at",
        },
        "scans": {
            "id", "user_id", "status", "stage", "progress", "source_kind",
            "engine_version", "model_version", "summary", "error_message",
            "created_at", "started_at", "completed_at",
        },
        "scan_files": {
            "id", "scan_id", "filename", "language", "size_bytes", "content",
            "sha256", "diagnostics",
        },
        "findings": {
            "id", "scan_id", "file_id", "source", "rule_id", "title", "message",
            "explanation", "remediation", "cwe", "severity", "confidence",
            "start_line", "end_line", "start_col", "end_col", "evidence",
            "metadata",
        },
        "function_analyses": {
            "id", "scan_id", "file_id", "function_name", "start_line", "end_line",
            "status", "risk_probability", "risk_band", "graph", "top_nodes",
            "diagnostics", "model_version",
        },
    }
    for table_name, column_names in expected_columns.items():
        assert set(tables[table_name].c.keys()) == column_names

    enum_columns = {
        ("scans", "status"): "scan_status",
        ("scans", "source_kind"): "source_kind",
        ("findings", "severity"): "severity",
        ("findings", "confidence"): "confidence",
        ("findings", "source"): "finding_source",
        ("function_analyses", "status"): "function_status",
        ("function_analyses", "risk_band"): "risk_band",
    }
    for (table_name, column_name), enum_name in enum_columns.items():
        column_type = tables[table_name].c[column_name].type
        assert getattr(column_type, "name", None) == enum_name
        assert getattr(column_type, "create_type", None) is False

    assert isinstance(tables["scans"].c["stage"].type, String)
    assert isinstance(tables["scan_files"].c["language"].type, String)

    assert hasattr(models.Finding, "metadata_")
    assert "metadata" in tables["findings"].c

    index_names = {
        index.name
        for table in tables.values()
        for index in table.indexes
    }
    assert {
        "ix_scans_user_id_created_at",
        "ix_findings_scan_id_severity_source",
        "ix_function_analyses_scan_id_status",
        "ix_scan_files_scan_id",
    } <= index_names


def test_analysis_facades_are_real_and_empty_artifact_reports_unavailable(
    tmp_path: Path,
) -> None:
    # W4 replaced the SAST stub: no files means no tools are invoked at all.
    outcome = run_sast([], tmp_path)
    assert outcome.findings == []
    assert outcome.diagnostics == []
    assert outcome.tools == {}
    assert outcome.findings_capped is False

    # W5 replaced the CAG stub with a real (empty-input) builder.
    assert analyze_cpp_files([]) == []

    # W6's scorer loads a real artifact; an empty directory is still unavailable.
    with pytest.raises(ModelUnavailable):
        load_scorer(tmp_path)
    status = artifact_status(tmp_path)
    assert status.ok is False
    assert status.model_version is None


def test_worker_module_is_implemented_not_a_stub() -> None:
    """W3 replaced the worker stubs with the real in-process queue/thread."""
    assert worker_module.worker_status() == {
        "running": False,
        "queue_depth": 0,
        "active_scan_id": None,
    }
    worker_module.start_worker()
    try:
        assert worker_module.worker_status()["running"] is True
    finally:
        worker_module.stop_worker()
    assert worker_module.worker_status()["running"] is False
