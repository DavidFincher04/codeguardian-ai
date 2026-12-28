"""Staging, path mapping, normalization, evidence and ordering tests."""

from __future__ import annotations

from pathlib import Path

from app.analysis.sast.normalize import (
    MAX_EVIDENCE_CHARS,
    cap_findings,
    extract_source_evidence,
    map_bandit_confidence,
    map_bandit_severity,
    map_semgrep_confidence,
    map_semgrep_severity,
    normalise_cwe,
    order_findings,
    truncate_evidence,
)
from app.analysis.sast.staging import (
    basename_for,
    lookup_path,
    normalise_language,
    path_key,
    sanitize_component,
    stage_files,
)
from app.analysis.sast.types import RawFinding, SourceFile


def _finding(
    rule_id: str,
    severity: str,
    start_line: int | None,
    *,
    filename: str = "a.js",
    source: str = "semgrep",
    message: str = "m",
) -> RawFinding:
    return RawFinding(
        source=source,
        rule_id=rule_id,
        title="t",
        message=message,
        explanation="e",
        remediation="r",
        cwe=None,
        severity=severity,
        confidence=None,
        start_line=start_line,
        end_line=start_line,
        start_col=1,
        end_col=2,
        evidence=None,
        metadata={"path": filename, "filename": filename},
    )


def test_stage_files_writes_sanitised_paths_and_maps_back(tmp_path: Path) -> None:
    workdir = tmp_path / "work"
    content = "line one\r\nline two\r\n"
    files = [
        SourceFile(
            id="../../escape id",
            filename="..\\..\\nested/My File.js",
            language="javascript",
            content=content,
        )
    ]

    staged, by_path, diagnostics = stage_files(files, workdir)

    assert diagnostics == []
    assert len(staged) == 1
    item = staged[0]
    assert item.language == "javascript"
    assert item.source.id == "../../escape id"
    assert item.path.parent.parent == workdir
    assert item.path.parent.name == sanitize_component("../../escape id", fallback="file")
    assert item.path.name == basename_for("..\\..\\nested/My File.js")
    assert item.path.name == "My_File.js"
    assert item.path.resolve().is_relative_to(workdir.resolve())
    with open(item.path, "r", encoding="utf-8", newline="") as handle:
        assert handle.read() == content

    assert by_path[path_key(item.path)] is item
    assert lookup_path(str(item.path), by_path, workdir=workdir) is item
    assert lookup_path(str(item.path.relative_to(workdir)), by_path, workdir=workdir) is item


def test_lookup_path_rejects_foreign_and_missing_paths(tmp_path: Path) -> None:
    workdir = tmp_path / "work"
    files = [
        SourceFile(id="f1", filename="app.js", language="javascript", content="x\n")
    ]
    staged, by_path, _ = stage_files(files, workdir)
    staged_path = staged[0].path

    assert lookup_path("", by_path, workdir=workdir) is None
    assert lookup_path(str(tmp_path / "other" / "app.js"), by_path, workdir=workdir) is None
    assert lookup_path("../outside.js", by_path, workdir=workdir) is None
    assert lookup_path(str(staged_path) + ".bak", by_path, workdir=workdir) is None


def test_stage_files_reports_unsupported_language(tmp_path: Path) -> None:
    files = [
        SourceFile(id="r1", filename="script.rb", language="ruby", content="puts 1\n"),
        SourceFile(id="p1", filename="ok.py", language="python", content="pass\n"),
    ]

    staged, by_path, diagnostics = stage_files(files, tmp_path / "work")

    assert [item.source.id for item in staged] == ["p1"]
    assert list(by_path.values()) == staged
    assert len(diagnostics) == 1
    diagnostic = diagnostics[0]
    assert diagnostic.code == "UNSUPPORTED_LANGUAGE"
    assert diagnostic.severity == "warning"
    assert diagnostic.file_id == "r1"
    assert diagnostic.filename == "script.rb"
    assert diagnostic.details == {"language": "ruby"}
    assert "ruby" in diagnostic.message


def test_language_aliases_and_sanitizers() -> None:
    assert normalise_language("Python") == "python"
    assert normalise_language(" JS ") == "javascript"
    assert normalise_language("ts") == "typescript"
    assert normalise_language("C++") == "cpp"
    assert normalise_language("cxx") == "cpp"
    assert normalise_language("c") == "c"
    assert normalise_language("ruby") is None
    assert normalise_language("") is None

    assert sanitize_component("", fallback="file") == "file"
    assert sanitize_component("..", fallback="file") == "file"
    assert sanitize_component("a b/c", fallback="file") == "a_b_c"
    assert len(sanitize_component("x" * 300, fallback="file")) == 120
    assert basename_for("a/b/c.py") == "c.py"
    assert basename_for("a\\b\\c.py") == "c.py"
    assert basename_for("") == "source.txt"


def test_severity_and_confidence_mappings() -> None:
    assert map_bandit_severity("HIGH") == "high"
    assert map_bandit_severity("MEDIUM") == "medium"
    assert map_bandit_severity("LOW") == "low"
    assert map_bandit_severity("medium") == "medium"
    assert map_bandit_severity("UNDEFINED") == "low"
    assert map_bandit_severity(None) == "low"

    assert map_semgrep_severity("ERROR") == "high"
    assert map_semgrep_severity("WARNING") == "medium"
    assert map_semgrep_severity("INFO") == "low"
    assert map_semgrep_severity("CRITICAL") == "critical"
    assert map_semgrep_severity("error") == "high"
    assert map_semgrep_severity("UNKNOWN") == "low"
    assert map_semgrep_severity(None) == "low"

    assert map_bandit_confidence("HIGH") == "high"
    assert map_bandit_confidence("Medium") == "medium"
    assert map_bandit_confidence("low") == "low"
    assert map_bandit_confidence("UNDEFINED") is None
    assert map_bandit_confidence(None) is None

    assert map_semgrep_confidence("HIGH") == "high"
    assert map_semgrep_confidence("low") == "low"
    assert map_semgrep_confidence("certain") is None
    assert map_semgrep_confidence(123) is None
    assert map_semgrep_confidence(None) is None


def test_normalise_cwe_uses_tool_values_only() -> None:
    assert normalise_cwe(None) is None
    assert normalise_cwe("") is None
    assert normalise_cwe("CWE-79") == "CWE-79"
    assert normalise_cwe("cwe-78") == "CWE-78"
    assert normalise_cwe("79") == "CWE-79"
    assert normalise_cwe(79) == "CWE-79"
    assert normalise_cwe(True) is None
    assert normalise_cwe({"id": 78, "name": "OS Command Injection"}) == "CWE-78"
    assert normalise_cwe({"id": "89"}) == "CWE-89"
    assert normalise_cwe({"id": "CWE-22"}) == "CWE-22"
    assert normalise_cwe({"name": "missing id"}) is None
    assert normalise_cwe(["CWE-79", "CWE-80"]) == "CWE-79"
    assert normalise_cwe([{"id": 120}]) == "CWE-120"
    assert normalise_cwe("not-a-cwe") is None
    assert normalise_cwe(3.14) is None


def test_truncate_evidence_limits_length_and_strips_trailing_newlines() -> None:
    assert truncate_evidence(None) is None
    assert truncate_evidence("") is None
    assert truncate_evidence("\r\n\n") is None
    assert truncate_evidence("abc\r\n") == "abc"
    assert truncate_evidence("abc", limit=3) == "abc"
    assert truncate_evidence("abcd", limit=3) == "abc"

    long_line = "x" * (MAX_EVIDENCE_CHARS + 50)
    truncated = truncate_evidence(long_line)
    assert truncated is not None
    assert len(truncated) == MAX_EVIDENCE_CHARS
    assert truncated.endswith("...")
    assert truncated[: MAX_EVIDENCE_CHARS - 3] == long_line[: MAX_EVIDENCE_CHARS - 3]


def test_extract_source_evidence_keeps_indentation_and_plain_text() -> None:
    source = SourceFile(
        id="f1",
        filename="app.js",
        language="javascript",
        content='\n    el.innerHTML = "<img src=x onerror=alert(1)>";\nnext line\n',
    )

    evidence = extract_source_evidence(source, 2, 2)
    assert evidence == '    el.innerHTML = "<img src=x onerror=alert(1)>";'
    # HTML-unsafe text is kept verbatim as plain text, not escaped or stripped.
    assert "<img src=x onerror=alert(1)>" in evidence
    assert "&lt;" not in evidence
    assert "&gt;" not in evidence

    multiline = extract_source_evidence(source, 2, 3)
    assert multiline == (
        '    el.innerHTML = "<img src=x onerror=alert(1)>";\nnext line'
    )

    assert extract_source_evidence(source, None, None) is None
    assert extract_source_evidence(source, 0, 1) is None
    assert extract_source_evidence(source, 99, 99) is None
    assert extract_source_evidence(source, 3, 99) == "next line"
    assert extract_source_evidence(None, 1, 1) is None


def test_extract_source_evidence_truncates_long_spans() -> None:
    source = SourceFile(
        id="f1",
        filename="long.js",
        language="javascript",
        content=("a" * 300) + "\n" + ("b" * 300) + "\n",
    )

    evidence = extract_source_evidence(source, 1, 2)
    assert evidence is not None
    assert len(evidence) == MAX_EVIDENCE_CHARS
    assert evidence.endswith("...")


def test_ordering_severity_line_filename_rule_and_missing_lines() -> None:
    findings = [
        _finding("r-info", "info", 1, filename="a.js"),
        _finding("r-low", "low", 1, filename="a.js"),
        _finding("r-medium-b", "medium", 2, filename="b.js"),
        _finding("r-medium-a", "medium", 2, filename="a.js"),
        _finding("r-high-line10", "high", 10, filename="a.js"),
        _finding("r-high-line2", "high", 2, filename="z.js"),
        _finding("r-high-none", "high", None, filename="a.js"),
        _finding("r-critical", "critical", 99, filename="z.js"),
        _finding("r-rule-b", "medium", 2, filename="a.js"),
        _finding("r-rule-a", "medium", 2, filename="a.js"),
    ]

    ordered = order_findings(findings)
    keys = [(f.severity, f.start_line, f.metadata["path"], f.rule_id) for f in ordered]

    assert keys == [
        ("critical", 99, "z.js", "r-critical"),
        ("high", 2, "z.js", "r-high-line2"),
        ("high", 10, "a.js", "r-high-line10"),
        ("high", None, "a.js", "r-high-none"),
        ("medium", 2, "a.js", "r-medium-a"),
        ("medium", 2, "a.js", "r-rule-a"),
        ("medium", 2, "a.js", "r-rule-b"),
        ("medium", 2, "b.js", "r-medium-b"),
        ("low", 1, "a.js", "r-low"),
        ("info", 1, "a.js", "r-info"),
    ]

    # Deterministic across input order.
    assert order_findings(list(reversed(findings))) == ordered


def test_cap_findings_truncates_and_flags() -> None:
    findings = [
        _finding("r-low", "low", 5),
        _finding("r-high", "high", 2),
        _finding("r-medium", "medium", 3),
    ]

    kept, capped = cap_findings(findings, 2)
    assert capped is True
    assert [f.rule_id for f in kept] == ["r-high", "r-medium"]

    all_kept, not_capped = cap_findings(findings, 3)
    assert not_capped is False
    assert [f.rule_id for f in all_kept] == ["r-high", "r-medium", "r-low"]

    none_kept, zero_capped = cap_findings(findings, 0)
    assert zero_capped is True
    assert none_kept == []

    empty, empty_capped = cap_findings([], 0)
    assert empty_capped is False
    assert empty == []
