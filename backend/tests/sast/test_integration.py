"""End-to-end SAST tests using the real Bandit and Semgrep binaries.

Binary-dependent tests skip only when the binary is genuinely unavailable;
the skip reason is logged at import time in ``helpers`` and attached to the
skip marker.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.analysis.sast import run_sast
from app.analysis.sast.normalize import SEVERITY_ORDER
from app.analysis.sast.types import SourceFile
from tests.sast.helpers import (
    BANDIT_AVAILABLE,
    BANDIT_SKIP_REASON,
    SEMGREP_AVAILABLE,
    SEMGREP_SKIP_REASON,
    bundled_rule_ids,
    fixture_paths,
    sample_project_files,
    source_file_from_path,
)

requires_bandit = pytest.mark.skipif(not BANDIT_AVAILABLE, reason=BANDIT_SKIP_REASON)
requires_semgrep = pytest.mark.skipif(not SEMGREP_AVAILABLE, reason=SEMGREP_SKIP_REASON)
requires_both = pytest.mark.skipif(
    not (BANDIT_AVAILABLE and SEMGREP_AVAILABLE),
    reason=f"{BANDIT_SKIP_REASON}; {SEMGREP_SKIP_REASON}",
)


def _all_fixture_files() -> list[SourceFile]:
    files: list[SourceFile] = []
    for rule_id in bundled_rule_ids():
        vulnerable, safe = fixture_paths(rule_id)
        assert vulnerable is not None and safe is not None
        files.append(
            source_file_from_path(
                f"vulnerable-{rule_id}",
                vulnerable,
                filename=f"vulnerable{vulnerable.suffix}",
            )
        )
        files.append(
            source_file_from_path(
                f"safe-{rule_id}",
                safe,
                filename=f"safe{safe.suffix}",
            )
        )
    return files


@requires_semgrep
def test_every_rule_fixture_reports_vulnerable_and_clean_safe(tmp_path: Path) -> None:
    rule_ids = bundled_rule_ids()
    outcome = run_sast(_all_fixture_files(), tmp_path)

    assert outcome.tools["semgrep"].ok is True
    assert outcome.tools["semgrep"].rerun is True
    assert outcome.tools["semgrep"].error is None
    assert "bandit" not in outcome.tools
    assert outcome.diagnostics == []
    assert outcome.findings_capped is False

    by_file: dict[str, list] = {}
    for finding in outcome.findings:
        file_id = finding.metadata["file_id"]
        by_file.setdefault(file_id, []).append(finding)

    for rule_id in rule_ids:
        vulnerable_findings = by_file.get(f"vulnerable-{rule_id}", [])
        matching = [f for f in vulnerable_findings if f.rule_id == rule_id]
        assert matching, f"vulnerable fixture for {rule_id} produced no finding"
        for finding in matching:
            assert finding.source == "semgrep"
            assert finding.title and finding.explanation and finding.remediation
            assert finding.cwe is not None and finding.cwe.startswith("CWE-")
            assert finding.severity in {"critical", "high", "medium", "low", "info"}
            assert finding.confidence in {"high", "medium", "low"}
            assert finding.start_line is not None and finding.start_line >= 1
            assert finding.evidence
        assert by_file.get(f"safe-{rule_id}", []) == [], (
            f"safe fixture for {rule_id} produced findings"
        )

    assert len(by_file) == len(rule_ids)


@requires_both
def test_sample_project_full_run(tmp_path: Path) -> None:
    files = sample_project_files()
    outcome = run_sast(files, tmp_path)

    assert set(outcome.tools) == {"bandit", "semgrep"}
    for name, status in outcome.tools.items():
        assert status.rerun is True, name
        assert status.ok is True, f"{name}: {status.error}"
        assert status.version, name
        assert status.error is None, name

    assert outcome.diagnostics == []
    assert outcome.findings_capped is False
    assert len(outcome.findings) == 16

    rule_ids = {f.rule_id for f in outcome.findings}
    assert {
        "B105",
        "B301",
        "B307",
        "B324",
        "B403",
        "B404",
        "B602",
        "cg.c.gets",
        "cg.c.sprintf",
        "cg.c.strcpy",
        "cg.js.dom-innerhtml",
        "cg.js.eval",
        "cg.js.hardcoded-secret",
        "cg.js.weak-hash",
    } <= rule_ids

    submitted_ids = {f.id for f in files}
    for finding in outcome.findings:
        assert finding.source in {"bandit", "semgrep"}
        assert finding.title and finding.message
        assert finding.explanation and finding.remediation
        assert finding.severity in SEVERITY_ORDER
        assert finding.confidence in {"high", "medium", "low"}
        assert finding.cwe is None or finding.cwe.startswith("CWE-")
        assert finding.metadata["file_id"] in submitted_ids
        assert finding.evidence
        assert finding.start_line is not None and finding.start_line >= 1

    # Ordering: severity then ascending start_line (missing last).
    sort_prefix = [
        (
            SEVERITY_ORDER[f.severity],
            f.start_line is None,
            f.start_line if f.start_line is not None else 0,
        )
        for f in outcome.findings
    ]
    assert sort_prefix == sorted(sort_prefix)


@requires_both
def test_sample_project_bandit_mapping_details(tmp_path: Path) -> None:
    outcome = run_sast(sample_project_files(), tmp_path)
    by_rule = {}
    for finding in outcome.findings:
        by_rule.setdefault(finding.rule_id, []).append(finding)

    b602 = by_rule["B602"][0]
    assert b602.source == "bandit"
    assert b602.severity == "high"
    assert b602.confidence == "high"
    assert b602.cwe == "CWE-78"
    assert b602.start_line == 21
    assert b602.start_col == 14
    assert b602.end_col == 78
    assert b602.evidence == (
        '    output = subprocess.check_output("ls -la " + path, shell=True, text=True)'
    )
    assert b602.metadata["file_id"] == "file-vulnerable.py"
    assert b602.metadata["filename"] == "vulnerable.py"

    b324 = by_rule["B324"][0]
    assert b324.severity == "high"
    assert b324.cwe == "CWE-327"

    b105 = by_rule["B105"][0]
    assert b105.severity == "low"
    assert b105.cwe == "CWE-259"

    eval_js = [f for f in by_rule["cg.js.eval"] if f.metadata["filename"] == "app.js"][0]
    assert eval_js.source == "semgrep"
    assert eval_js.severity == "high"
    assert eval_js.cwe == "CWE-95"
    assert eval_js.start_line == 16
    assert eval_js.evidence == "  return eval(userInput);"
    assert eval_js.metadata["file_id"] == "file-app.js"


@requires_both
def test_mixed_language_with_unsupported_file(tmp_path: Path) -> None:
    files = sample_project_files() + [
        SourceFile(id="file-notes.rb", filename="notes.rb", language="ruby", content="puts 1\n")
    ]
    outcome = run_sast(files, tmp_path)

    assert set(outcome.tools) == {"bandit", "semgrep"}
    assert all(status.ok for status in outcome.tools.values())
    assert [d.code for d in outcome.diagnostics] == ["UNSUPPORTED_LANGUAGE"]
    assert outcome.diagnostics[0].file_id == "file-notes.rb"
    assert len(outcome.findings) == 16


@requires_both
def test_empty_supported_files_produce_no_findings(tmp_path: Path) -> None:
    files = [
        SourceFile(id="empty-py", filename="empty.py", language="python", content=""),
        SourceFile(id="empty-js", filename="empty.js", language="javascript", content=""),
        SourceFile(id="empty-c", filename="empty.c", language="c", content=""),
    ]
    outcome = run_sast(files, tmp_path)

    assert set(outcome.tools) == {"bandit", "semgrep"}
    assert outcome.tools["bandit"].ok is True
    assert outcome.tools["semgrep"].ok is True
    assert outcome.findings == []
    assert outcome.diagnostics == []
    assert outcome.findings_capped is False


@requires_both
def test_real_tool_routing_per_language(tmp_path: Path) -> None:
    py_only = run_sast(
        [
            SourceFile(
                id="py-1",
                filename="run.py",
                language="python",
                content=(
                    "import subprocess\n\n"
                    "def run(cmd):\n"
                    "    return subprocess.check_output(cmd, shell=True)\n"
                ),
            )
        ],
        tmp_path / "python",
    )
    assert set(py_only.tools) == {"bandit"}
    assert py_only.tools["bandit"].ok is True
    assert py_only.tools["bandit"].rerun is True
    assert {f.source for f in py_only.findings} == {"bandit"}
    assert any(f.rule_id == "B602" for f in py_only.findings)

    js_only = run_sast(
        [
            SourceFile(
                id="js-1",
                filename="app.js",
                language="javascript",
                content="export function f(x) { return eval(x); }\n",
            )
        ],
        tmp_path / "javascript",
    )
    assert set(js_only.tools) == {"semgrep"}
    assert js_only.tools["semgrep"].ok is True
    assert js_only.tools["semgrep"].rerun is True
    assert {f.source for f in js_only.findings} == {"semgrep"}
    assert any(f.rule_id == "cg.js.eval" for f in js_only.findings)


@requires_both
def test_max_findings_caps_and_adds_warning_diagnostic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    full = run_sast(sample_project_files(), tmp_path / "full")
    monkeypatch.setenv("MAX_FINDINGS", "2")
    capped = run_sast(sample_project_files(), tmp_path / "capped")

    assert capped.findings_capped is True
    assert len(capped.findings) == 2
    assert capped.findings == full.findings[:2]
    capped_diags = [d for d in capped.diagnostics if d.code == "FINDINGS_CAPPED"]
    assert len(capped_diags) == 1
    diagnostic = capped_diags[0]
    assert diagnostic.severity == "warning"
    assert diagnostic.details == {"max_findings": 2, "total_findings": 16}
    assert "2" in diagnostic.message
