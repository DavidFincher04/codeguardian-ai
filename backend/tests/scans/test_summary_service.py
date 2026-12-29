"""Slice 1: scan summary + terminal status tests (owner W3)."""

from __future__ import annotations

from types import SimpleNamespace

from app.models import (
    FindingSource,
    FunctionStatus,
    RiskBand,
    ScanStatus,
    Severity,
)
from app.schemas.common import GraphMode
from app.schemas.scans import ScanSummary
from app.services.summary_service import (
    build_initial_summary,
    compute_summary,
    determine_terminal_status,
    empty_summary,
    make_diagnostic,
    normalize_summary,
    top_cwes,
)


def _finding(
    *,
    severity=Severity.high,
    source=FindingSource.semgrep,
    cwe: str | None = "CWE-79",
    file_id: str = "f1",
):
    return SimpleNamespace(
        severity=severity, source=source, cwe=cwe, file_id=file_id
    )


def _function(
    *,
    status=FunctionStatus.scored,
    risk_band: RiskBand | None = RiskBand.high,
    graph=None,
    diagnostics=(),
):
    return SimpleNamespace(
        status=status,
        risk_band=risk_band,
        graph=graph,
        diagnostics=list(diagnostics),
    )


def _file(file_id: str = "f1", language: str = "python"):
    return SimpleNamespace(id=file_id, language=language)


# ---------------------------------------------------------------------------
# Empty / initial / normalize
# ---------------------------------------------------------------------------


def test_empty_summary_is_complete_and_schema_valid() -> None:
    summary = empty_summary()
    validated = ScanSummary.model_validate(summary)
    assert validated.files_total == 0
    assert validated.graph_mode is GraphMode.full
    assert validated.findings_by_severity == {
        Severity.critical: 0,
        Severity.high: 0,
        Severity.medium: 0,
        Severity.low: 0,
        Severity.info: 0,
    }
    assert validated.findings_by_source == {
        FindingSource.bandit: 0,
        FindingSource.semgrep: 0,
    }
    assert validated.functions_by_band == {
        RiskBand.low: 0,
        RiskBand.medium: 0,
        RiskBand.high: 0,
    }
    assert validated.diagnostics == []


def test_build_initial_summary_counts_and_diagnostics() -> None:
    diag = make_diagnostic(
        "UNSUPPORTED_FILE",
        "Skipped notes.txt",
        severity="warning",
        stage="detecting",
        filename="notes.txt",
    )
    summary = build_initial_summary(files_scanned=2, files_skipped=1, diagnostics=[diag])

    assert summary["files_total"] == 3
    assert summary["files_scanned"] == 2
    assert summary["files_skipped"] == 1
    assert summary["graph_mode"] == "full"
    assert summary["diagnostics"] == [diag]
    assert summary["findings_total"] == 0
    ScanSummary.model_validate(summary)


def test_build_initial_summary_dedupes_identical_diagnostics() -> None:
    diag = make_diagnostic("UNSUPPORTED_FILE", "Skipped", filename="a.txt")
    summary = build_initial_summary(
        files_scanned=1, files_skipped=0, diagnostics=[diag, dict(diag)]
    )
    assert len(summary["diagnostics"]) == 1


def test_normalize_summary_fills_missing_keys_for_old_rows() -> None:
    normalized = normalize_summary({"files_total": 4, "files_scanned": "2"})
    assert normalized["files_total"] == 4
    assert normalized["files_scanned"] == 2
    assert normalized["files_skipped"] == 0
    assert normalized["findings_by_severity"]["high"] == 0
    assert normalized["functions_by_band"] == {"low": 0, "medium": 0, "high": 0}
    assert normalized["graph_mode"] == "full"
    assert normalized["diagnostics"] == []
    ScanSummary.model_validate(normalized)


def test_normalize_summary_handles_non_mapping_and_invalid_mode() -> None:
    assert normalize_summary(None) == empty_summary()
    assert normalize_summary({"graph_mode": "bogus"})["graph_mode"] == "full"
    assert (
        normalize_summary({"graph_mode": "bogus"}, graph_mode="lite")["graph_mode"]
        == "lite"
    )


def test_normalize_summary_filters_invalid_diagnostics_and_languages() -> None:
    normalized = normalize_summary(
        {
            "diagnostics": [
                {"code": "X", "message": "ok", "severity": "nope", "stage": "nope"},
                {"code": "", "message": "bad"},
                "not-a-dict",
            ],
            "findings_by_language": {"python": 2, "cobol": 5, "javascript": 0},
        }
    )
    assert len(normalized["diagnostics"]) == 1
    assert normalized["diagnostics"][0]["severity"] == "warning"
    assert normalized["diagnostics"][0]["stage"] == "detecting"
    assert normalized["findings_by_language"] == {"python": 2}
    ScanSummary.model_validate(normalized)


# ---------------------------------------------------------------------------
# top_cwes
# ---------------------------------------------------------------------------


def test_top_cwes_orders_by_count_then_cwe_and_caps_at_ten() -> None:
    findings = [
        _finding(cwe="CWE-20"),
        _finding(cwe="CWE-79"),
        _finding(cwe="CWE-79"),
        _finding(cwe=None),
        _finding(cwe="CWE-89"),
    ]
    # Add 10 more distinct CWEs with count 1 to test the cap after tie ordering.
    findings += [_finding(cwe=f"CWE-{100 + i}") for i in range(10)]

    result = top_cwes(findings)
    assert len(result) == 10
    assert result[0] == {"cwe": "CWE-79", "count": 2}
    # All remaining entries have count 1, ordered ascending by CWE string.
    cwes = [item["cwe"] for item in result[1:]]
    assert cwes == sorted(cwes)
    assert "CWE-100" in cwes  # lexical ascending puts CWE-100 before CWE-20


def test_top_cwes_ignores_blank_and_non_string() -> None:
    findings = [
        _finding(cwe=None),
        _finding(cwe=""),
        _finding(cwe="   "),
        SimpleNamespace(cwe=123),
    ]
    assert top_cwes(findings) == []


# ---------------------------------------------------------------------------
# compute_summary
# ---------------------------------------------------------------------------


def test_compute_summary_counts_rows_and_preserves_intake_diagnostics() -> None:
    intake = make_diagnostic(
        "UNSUPPORTED_FILE", "Skipped notes.txt", filename="notes.txt", stage="detecting"
    )
    files = [_file("f1", "python"), _file("f2", "javascript")]
    findings = [
        _finding(severity=Severity.high, source=FindingSource.bandit, cwe="CWE-78", file_id="f1"),
        _finding(severity=Severity.low, source=FindingSource.semgrep, cwe="CWE-79", file_id="f2"),
        _finding(severity=Severity.high, source=FindingSource.semgrep, cwe=None, file_id="f2"),
    ]
    functions = [
        _function(status=FunctionStatus.scored, risk_band=RiskBand.high, graph={"nodes": []}),
        _function(status=FunctionStatus.scored, risk_band=RiskBand.low, graph={"nodes": []}),
        _function(
            status=FunctionStatus.skipped,
            risk_band=None,
            diagnostics=[
                make_diagnostic(
                    "MODEL_UNAVAILABLE", "Model missing", severity="warning", stage="scoring"
                )
            ],
        ),
    ]

    summary, status = compute_summary(
        files=files,
        findings=findings,
        functions=functions,
        existing_summary={"files_skipped": 1, "diagnostics": [intake]},
    )

    assert status is ScanStatus.partial
    assert summary["files_total"] == 3
    assert summary["files_scanned"] == 2
    assert summary["files_skipped"] == 1
    assert summary["findings_total"] == 3
    assert summary["findings_by_severity"]["high"] == 2
    assert summary["findings_by_severity"]["low"] == 1
    assert summary["findings_by_source"] == {"bandit": 1, "semgrep": 2}
    assert summary["findings_by_language"] == {"python": 1, "javascript": 2}
    assert summary["top_cwes"] == [
        {"cwe": "CWE-78", "count": 1},
        {"cwe": "CWE-79", "count": 1},
    ]
    assert summary["functions_total"] == 3
    assert summary["functions_scored"] == 2
    assert summary["functions_skipped"] == 1
    assert summary["functions_failed"] == 0
    assert summary["functions_by_band"] == {"low": 1, "medium": 0, "high": 1}
    codes = [d["code"] for d in summary["diagnostics"]]
    assert codes == ["UNSUPPORTED_FILE", "MODEL_UNAVAILABLE"]
    ScanSummary.model_validate(summary)


def test_compute_summary_completed_for_clean_successful_scan() -> None:
    files = [_file("f1", "python")]
    functions = [
        _function(status=FunctionStatus.scored, risk_band=RiskBand.low, graph={"nodes": []})
    ]
    summary, status = compute_summary(
        files=files,
        findings=[],
        functions=functions,
        existing_summary=empty_summary(),
    )
    assert status is ScanStatus.completed
    assert summary["findings_total"] == 0
    assert summary["files_total"] == 1
    assert summary["functions_by_band"] == {"low": 1, "medium": 0, "high": 0}


def test_compute_summary_partial_when_findings_capped_or_function_failed() -> None:
    files = [_file("f1", "c")]
    functions = [
        _function(status=FunctionStatus.failed, risk_band=None, graph={"nodes": []})
    ]
    summary, status = compute_summary(
        files=files,
        findings=[],
        functions=functions,
        findings_capped=True,
    )
    assert status is ScanStatus.partial
    assert summary["findings_capped"] is True
    assert summary["functions_failed"] == 1


def test_compute_summary_partial_with_warning_diagnostic_even_with_tools_ok() -> None:
    summary, status = compute_summary(
        files=[_file("f1", "python")],
        findings=[],
        functions=[],
        extra_diagnostics=[make_diagnostic("CAG_TOOL_WARNING", "warn", severity="warning")],
        usable_output=True,
    )
    assert status is ScanStatus.partial
    assert summary["findings_capped"] is False


def test_compute_summary_failed_when_no_usable_output() -> None:
    files = [_file("f1", "python")]
    summary, status = compute_summary(
        files=files,
        findings=[],
        functions=[],
        extra_diagnostics=[
            make_diagnostic("SAST_TOOL_FAILED", "boom", severity="error", stage="sast")
        ],
        tools={},
    )
    assert status is ScanStatus.failed
    assert summary["files_scanned"] == 1


def test_compute_summary_usable_output_from_tools_map() -> None:
    _, status = compute_summary(
        files=[_file("f1", "python")],
        findings=[],
        functions=[],
        tools={"bandit": {"ok": True}},
    )
    assert status is ScanStatus.completed


def test_compute_summary_zero_findings_from_successful_tool_is_completed() -> None:
    _, status = compute_summary(
        files=[_file("f1", "python")],
        findings=[],
        functions=[],
        tools={"bandit": SimpleNamespace(ok=True)},
        extra_diagnostics=[
            make_diagnostic("MODEL_UNAVAILABLE", "info only", severity="info", stage="scoring")
        ],
    )
    assert status is ScanStatus.completed


# ---------------------------------------------------------------------------
# determine_terminal_status matrix
# ---------------------------------------------------------------------------


def test_determine_terminal_status_failed_only_without_output() -> None:
    assert determine_terminal_status(empty_summary(), usable_output=False) is ScanStatus.failed


def test_determine_terminal_status_completed() -> None:
    assert determine_terminal_status(empty_summary(), usable_output=True) is ScanStatus.completed


def test_determine_terminal_status_partial_conditions() -> None:
    base = empty_summary()
    for patch in (
        {"files_skipped": 1},
        {"functions_skipped": 1},
        {"functions_failed": 1},
        {"findings_capped": True},
        {
            "diagnostics": [
                make_diagnostic("X", "x", severity="warning"),
            ]
        },
    ):
        summary = dict(base)
        summary.update(patch)
        assert (
            determine_terminal_status(summary, usable_output=True) is ScanStatus.partial
        )


def test_info_diagnostics_do_not_downgrade_completed() -> None:
    summary = empty_summary()
    summary["diagnostics"] = [make_diagnostic("NOTE", "info", severity="info")]
    assert determine_terminal_status(summary, usable_output=True) is ScanStatus.completed
