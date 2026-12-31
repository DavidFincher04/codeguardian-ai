"""Adapter parsing, mapping, routing and failure-path tests (deterministic)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from app.analysis.sast import bandit_adapter, semgrep_adapter
from app.analysis.sast import run_sast
from app.analysis.sast.bandit_adapter import parse_bandit_output
from app.analysis.sast.config import load_settings
from app.analysis.sast.explanations import load_explanations
from app.analysis.sast.runner import CommandResult
from app.analysis.sast.semgrep_adapter import (
    normalise_check_id,
    parse_semgrep_output,
)
from app.analysis.sast.types import SourceFile
from tests.sast.helpers import EXPLANATIONS_DIR, staged_file_for


def _js_file(content: str = "eval(userInput);\n") -> SourceFile:
    return SourceFile(
        id="js-1", filename="app.js", language="javascript", content=content
    )


def _py_file(content: str = "eval(user_input)\n") -> SourceFile:
    return SourceFile(
        id="py-1", filename="app.py", language="python", content=content
    )


def _semgrep_payload(
    path: str | Path,
    *,
    check_id: str = "rules/cg.js.eval",
    message: str = "Avoid eval().",
    severity: str = "ERROR",
    metadata: dict | None = None,
    start_line: int = 1,
    end_line: int = 1,
    start_col: int = 1,
    end_col: int = 5,
) -> dict:
    return {
        "results": [
            {
                "check_id": check_id,
                "path": str(path),
                "start": {"line": start_line, "col": start_col},
                "end": {"line": end_line, "col": end_col},
                "extra": {
                    "message": message,
                    "severity": severity,
                    "metadata": metadata if metadata is not None else {},
                },
            }
        ],
        "errors": [],
        "paths": {"scanned": [str(path)]},
    }


def _bandit_payload(filename: str | Path, **overrides: object) -> dict:
    result: dict[str, object] = {
        "filename": str(filename),
        "test_id": "B602",
        "test_name": "subprocess_popen_with_shell_equals_true",
        "issue_text": "subprocess call with shell=True identified, security issue.",
        "issue_severity": "HIGH",
        "issue_confidence": "HIGH",
        "issue_cwe": {"id": 78, "name": "Improper Neutralization of Special Elements used in an OS Command ('OS Command Injection')"},
        "line_number": 2,
        "line_range": [2, 3],
        "col_offset": 4,
        "end_col_offset": 10,
        "code": "2 output = run(cmd, shell=True)\n",
        "more_info": "https://bandit.readthedocs.io/",
    }
    result.update(overrides)
    return {"results": [result], "errors": []}


# ---------------------------------------------------------------------------
# Semgrep parsing
# ---------------------------------------------------------------------------


def test_normalise_check_id_strips_config_prefix() -> None:
    assert normalise_check_id("rules/semgrep/javascript/cg.js.eval") == "cg.js.eval"
    assert normalise_check_id("cg.js.eval") == "cg.js.eval"
    assert normalise_check_id("C:\\rules\\cg.c.strcpy") == "cg.c.strcpy"
    assert normalise_check_id("  cg.ts.dangerously-set-inner-html  ") == (
        "cg.ts.dangerously-set-inner-html"
    )
    assert normalise_check_id("other.rule") == "other.rule"
    assert normalise_check_id("") == ""


def test_semgrep_parse_maps_fields_cwe_confidence_and_evidence(
    tmp_path: Path,
) -> None:
    content = '\n    el.innerHTML = "<img src=x onerror=alert(1)>";\n'
    staged, by_path, _ = staged_file_for(
        tmp_path, file_id="js-7", filename="page.js", content=content
    )
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _semgrep_payload(
        staged.path,
        check_id="rules/semgrep/javascript/cg.js.dom-innerhtml",
        message="Assigning non-literal to innerHTML.",
        severity="WARNING",
        metadata={
            "category": "security",
            "cwe": "CWE-79",
            "confidence": "medium",
            "title": "Metadata title",
            "references": ["https://cwe.mitre.org/data/definitions/79.html"],
        },
        start_line=2,
        end_line=2,
        start_col=5,
        end_col=26,
    )

    findings = parse_semgrep_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )

    assert len(findings) == 1
    finding = findings[0]
    assert finding.source == "semgrep"
    assert finding.rule_id == "cg.js.dom-innerhtml"
    assert finding.title == explanations["cg.js.dom-innerhtml"].title
    assert finding.message == "Assigning non-literal to innerHTML."
    assert finding.explanation == explanations["cg.js.dom-innerhtml"].explanation
    assert finding.remediation == explanations["cg.js.dom-innerhtml"].remediation
    assert finding.cwe == "CWE-79"
    assert finding.severity == "medium"
    assert finding.confidence == "medium"
    assert finding.start_line == 2
    assert finding.end_line == 2
    assert finding.start_col == 5
    assert finding.end_col == 26
    assert finding.evidence == '    el.innerHTML = "<img src=x onerror=alert(1)>";'
    assert finding.metadata["tool"] == "semgrep"
    assert finding.metadata["check_id"] == "cg.js.dom-innerhtml"
    assert finding.metadata["raw_check_id"] == (
        "rules/semgrep/javascript/cg.js.dom-innerhtml"
    )
    assert finding.metadata["path"] == "page.js"
    assert finding.metadata["file_id"] == "js-7"
    assert finding.metadata["language"] == "javascript"
    assert finding.metadata["semgrep_severity"] == "WARNING"
    assert finding.metadata["category"] == "security"
    assert finding.metadata["cwe"] == "CWE-79"
    assert finding.metadata["confidence"] == "medium"
    assert finding.metadata["references"] == [
        "https://cwe.mitre.org/data/definitions/79.html"
    ]


def test_semgrep_parse_severity_and_confidence_mappings(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, content="eval(x);\n")
    explanations = load_explanations(EXPLANATIONS_DIR)

    cases = [
        ("ERROR", "high", "high", "CWE-95"),
        ("WARNING", "medium", "medium", "CWE-79"),
        ("INFO", "low", "low", None),
    ]
    for severity, expected_severity, confidence, cwe in cases:
        metadata: dict[str, object] = {"confidence": confidence}
        if cwe is not None:
            metadata["cwe"] = cwe
        payload = _semgrep_payload(
            staged.path, severity=severity, metadata=metadata
        )
        finding = parse_semgrep_output(
            payload, by_path, workdir=tmp_path, explanations=explanations
        )[0]
        assert finding.severity == expected_severity
        assert finding.confidence == confidence
        assert finding.cwe == cwe


def test_semgrep_parse_message_falls_back_to_title(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, content="eval(x);\n")
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _semgrep_payload(staged.path, message="")

    finding = parse_semgrep_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.message == explanations["cg.js.eval"].title
    assert finding.title == explanations["cg.js.eval"].title


def test_semgrep_parse_unknown_rule_uses_generic_explanation(
    tmp_path: Path,
) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, content="weird(x);\n")
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _semgrep_payload(
        staged.path,
        check_id="rules/cg.js.unknown-check",
        message="Original tool message about weird().",
        severity="WARNING",
        metadata={"title": "Metadata hint title", "confidence": "low"},
    )

    finding = parse_semgrep_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.rule_id == "cg.js.unknown-check"
    assert finding.title == "Metadata hint title"
    assert finding.message == "Original tool message about weird()."
    assert finding.cwe is None
    assert finding.confidence == "low"
    assert "Original tool message about weird()." in finding.explanation
    assert "cg.js.unknown-check" in finding.explanation
    assert finding.remediation.strip()


def test_semgrep_parse_rejects_foreign_and_unknown_paths(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, content="eval(x);\n")
    explanations = load_explanations(EXPLANATIONS_DIR)
    foreign = tmp_path.parent / "outside.js"
    missing_inside = tmp_path / "file-other" / "missing.js"

    for bad_path in (foreign, missing_inside, Path("file-1") / ".." / "escape.js"):
        payload = _semgrep_payload(bad_path)
        assert (
            parse_semgrep_output(
                payload, by_path, workdir=tmp_path, explanations=explanations
            )
            == []
        )

    # A result for the staged path still parses, proving only foreign paths were dropped.
    assert len(
        parse_semgrep_output(
            _semgrep_payload(staged.path), by_path, workdir=tmp_path, explanations=explanations
        )
    ) == 1


def test_parse_semgrep_output_rejects_invalid_shapes(tmp_path: Path) -> None:
    _, by_path, _ = staged_file_for(tmp_path, content="eval(x);\n")
    explanations = load_explanations(EXPLANATIONS_DIR)

    for payload in ([], "text", {}, {"results": None}, {"results": "nope"}):
        with pytest.raises(ValueError):
            parse_semgrep_output(
                payload, by_path, workdir=tmp_path, explanations=explanations
            )


# ---------------------------------------------------------------------------
# Bandit parsing
# ---------------------------------------------------------------------------


def test_bandit_parse_maps_fields_offsets_cwe_and_evidence(tmp_path: Path) -> None:
    content = (
        "import subprocess\n"
        '    output = subprocess.check_output("ls " + path, shell=True)\n'
        "    return output\n"
    )
    staged, by_path, _ = staged_file_for(
        tmp_path, file_id="py-3", filename="run.py", language="python", content=content
    )
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _bandit_payload(staged.path)

    findings = parse_bandit_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )

    assert len(findings) == 1
    finding = findings[0]
    assert finding.source == "bandit"
    assert finding.rule_id == "B602"
    assert finding.title == explanations["B602"].title
    assert finding.message == (
        "subprocess call with shell=True identified, security issue."
    )
    assert finding.explanation == explanations["B602"].explanation
    assert finding.remediation == explanations["B602"].remediation
    assert finding.cwe == "CWE-78"
    assert finding.severity == "high"
    assert finding.confidence == "high"
    assert finding.start_line == 2
    assert finding.end_line == 3
    # Bandit offsets are 0-based; normalized columns are 1-based.
    assert finding.start_col == 5
    assert finding.end_col == 11
    assert finding.evidence == (
        '    output = subprocess.check_output("ls " + path, shell=True)\n'
        "    return output"
    )
    assert finding.metadata["tool"] == "bandit"
    assert finding.metadata["test_id"] == "B602"
    assert finding.metadata["test_name"] == "subprocess_popen_with_shell_equals_true"
    assert finding.metadata["issue_severity"] == "HIGH"
    assert finding.metadata["issue_confidence"] == "HIGH"
    assert finding.metadata["file_id"] == "py-3"
    assert finding.metadata["filename"] == "run.py"
    assert finding.metadata["language"] == "python"
    assert finding.metadata["more_info"] == "https://bandit.readthedocs.io/"
    assert finding.metadata["line_range"] == [2, 3]


def test_bandit_parse_missing_cwe_and_code_evidence_fallback(
    tmp_path: Path,
) -> None:
    staged, by_path, _ = staged_file_for(
        tmp_path, language="python", content="x = 1\n"
    )
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _bandit_payload(
        staged.path,
        test_id="B307",
        test_name="eval",
        issue_text="Use of possibly insecure function - consider using safer ast.literal_eval.",
        issue_severity="MEDIUM",
        issue_confidence="HIGH",
        issue_cwe=None,
        line_number=99,
        line_range=None,
        col_offset=None,
        end_col_offset=None,
        code="99 os.system(user_input)\n",
        more_info=None,
    )

    finding = parse_bandit_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.cwe is None
    assert "cwe" not in finding.metadata
    assert finding.severity == "medium"
    assert finding.confidence == "high"
    assert finding.start_line == 99
    assert finding.end_line == 99
    assert finding.start_col is None
    assert finding.end_col is None
    # Source lookup fails past EOF, so evidence falls back to Bandit's code field.
    assert finding.evidence == "os.system(user_input)"
    assert "more_info" not in finding.metadata
    assert "line_range" not in finding.metadata


def test_bandit_parse_derives_lines_from_line_range(tmp_path: Path) -> None:
    content = "a\nb\nc\nd\n    bad_call()\ne\n"
    staged, by_path, _ = staged_file_for(
        tmp_path, language="python", content=content
    )
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _bandit_payload(
        staged.path,
        line_number=None,
        line_range=[4, 5],
        col_offset=0,
        end_col_offset=4,
    )

    finding = parse_bandit_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.start_line == 4
    assert finding.end_line == 5
    assert finding.start_col == 1
    assert finding.end_col == 5
    assert finding.evidence == "d\n    bad_call()"


def test_bandit_parse_unknown_rule_uses_generic_explanation(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, language="python", content="x = 1\n")
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _bandit_payload(
        staged.path,
        test_id="B999",
        test_name="custom_bandit_check",
        issue_text="Custom Bandit message.",
        issue_severity="LOW",
        issue_confidence="MEDIUM",
        issue_cwe={"id": 200},
    )

    finding = parse_bandit_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.rule_id == "B999"
    assert finding.title == "custom_bandit_check"
    assert finding.message == "Custom Bandit message."
    assert "Custom Bandit message." in finding.explanation
    assert "B999" in finding.explanation
    assert finding.severity == "low"
    assert finding.confidence == "medium"
    # CWE still comes from Bandit's own issue metadata.
    assert finding.cwe == "CWE-200"


def test_bandit_parse_empty_issue_text_falls_back_to_title(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, language="python", content="x = 1\n")
    explanations = load_explanations(EXPLANATIONS_DIR)
    payload = _bandit_payload(
        staged.path,
        test_id="B999",
        test_name="some_custom_check",
        issue_text="",
        issue_cwe=None,
    )

    finding = parse_bandit_output(
        payload, by_path, workdir=tmp_path, explanations=explanations
    )[0]

    assert finding.message == "some_custom_check"
    assert finding.title == "some_custom_check"
    assert finding.cwe is None


def test_bandit_parse_rejects_foreign_paths(tmp_path: Path) -> None:
    staged, by_path, _ = staged_file_for(tmp_path, language="python", content="x = 1\n")
    explanations = load_explanations(EXPLANATIONS_DIR)

    for bad_path in (
        tmp_path.parent / "outside.py",
        tmp_path / "other" / "missing.py",
        "",
    ):
        assert (
            parse_bandit_output(
                _bandit_payload(bad_path), by_path, workdir=tmp_path, explanations=explanations
            )
            == []
        )

    assert len(
        parse_bandit_output(
            _bandit_payload(staged.path), by_path, workdir=tmp_path, explanations=explanations
        )
    ) == 1


def test_parse_bandit_output_rejects_invalid_shapes(tmp_path: Path) -> None:
    _, by_path, _ = staged_file_for(tmp_path, language="python", content="x = 1\n")
    explanations = load_explanations(EXPLANATIONS_DIR)

    for payload in ([], "text", {}, {"results": None}, {"results": {}}):
        with pytest.raises(ValueError):
            parse_bandit_output(
                payload, by_path, workdir=tmp_path, explanations=explanations
            )


# ---------------------------------------------------------------------------
# Routing and failure paths through run_sast (monkeypatched tools)
# ---------------------------------------------------------------------------


def test_routing_python_only_invokes_bandit_with_fixed_argv(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(bandit_adapter, "bandit_available", lambda: True)
    calls: list[dict] = []

    def fake_bandit(argv, *, cwd, workdir, timeout, binary=None):
        calls.append({"argv": argv, "cwd": cwd, "workdir": workdir, "timeout": timeout})
        return CommandResult(0, json.dumps({"results": []}), "", False, None)

    def fail_semgrep(*args, **kwargs):
        raise AssertionError("semgrep must not run for Python-only input")

    monkeypatch.setattr(bandit_adapter, "run_command", fake_bandit)
    monkeypatch.setattr(semgrep_adapter, "run_command", fail_semgrep)

    outcome = run_sast([_py_file()], tmp_path)

    assert set(outcome.tools) == {"bandit"}
    assert outcome.tools["bandit"].ok is True
    assert outcome.tools["bandit"].rerun is True
    assert outcome.findings == []
    assert outcome.diagnostics == []
    assert len(calls) == 1
    argv = calls[0]["argv"]
    assert argv[:6] == [sys.executable, "-m", "bandit", "-f", "json", "--exit-zero"]
    assert len(argv) == 7
    assert argv[6].endswith("app.py")
    assert Path(argv[6]).resolve().is_relative_to(tmp_path.resolve())
    assert calls[0]["cwd"] == tmp_path
    assert calls[0]["timeout"] == 45.0


def test_routing_js_only_invokes_semgrep_with_required_flags(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(semgrep_adapter, "resolve_semgrep_binary", lambda _: "semgrep")
    calls: list[dict] = []

    def fake_semgrep(argv, *, cwd, workdir, timeout, binary=None):
        calls.append({"argv": argv, "cwd": cwd, "workdir": workdir, "timeout": timeout})
        return CommandResult(
            0,
            json.dumps({"results": [], "errors": [], "paths": {"scanned": []}}),
            "",
            False,
            None,
        )

    def fail_bandit(*args, **kwargs):
        raise AssertionError("bandit must not run for JS-only input")

    monkeypatch.setattr(semgrep_adapter, "run_command", fake_semgrep)
    monkeypatch.setattr(bandit_adapter, "run_command", fail_bandit)

    outcome = run_sast([_js_file()], tmp_path)

    assert set(outcome.tools) == {"semgrep"}
    assert outcome.tools["semgrep"].ok is True
    assert outcome.tools["semgrep"].rerun is True
    assert outcome.findings == []
    assert outcome.diagnostics == []
    assert len(calls) == 1
    argv = calls[0]["argv"]
    assert argv[0] == "semgrep"
    assert argv[1:8] == [
        "--config",
        str(load_settings().semgrep_rules_dir),
        "--json",
        "--metrics=off",
        "--disable-version-check",
        "--jobs=1",
        "--max-memory=256",
    ]
    assert len(argv) == 9
    assert argv[8].endswith("app.js")
    assert Path(argv[8]).resolve().is_relative_to(tmp_path.resolve())
    assert calls[0]["cwd"] == tmp_path
    assert calls[0]["timeout"] == 45.0


def test_routing_mixed_language_invokes_both_tools(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(bandit_adapter, "bandit_available", lambda: True)
    monkeypatch.setattr(semgrep_adapter, "resolve_semgrep_binary", lambda _: "semgrep")
    invoked: list[str] = []

    def fake_bandit(*args, **kwargs):
        invoked.append("bandit")
        return CommandResult(0, json.dumps({"results": []}), "", False, None)

    def fake_semgrep(*args, **kwargs):
        invoked.append("semgrep")
        return CommandResult(
            0,
            json.dumps({"results": [], "errors": [], "paths": {"scanned": []}}),
            "",
            False,
            None,
        )

    monkeypatch.setattr(bandit_adapter, "run_command", fake_bandit)
    monkeypatch.setattr(semgrep_adapter, "run_command", fake_semgrep)

    outcome = run_sast([_py_file(), _js_file()], tmp_path)

    assert invoked == ["bandit", "semgrep"]
    assert set(outcome.tools) == {"bandit", "semgrep"}
    assert all(status.ok for status in outcome.tools.values())


def test_routing_unsupported_and_empty_inputs(tmp_path: Path) -> None:
    empty_outcome = run_sast([], tmp_path / "empty")
    assert empty_outcome.findings == []
    assert empty_outcome.diagnostics == []
    assert empty_outcome.tools == {}
    assert empty_outcome.findings_capped is False

    unsupported = SourceFile(
        id="rb-1", filename="script.rb", language="ruby", content="puts 1\n"
    )
    outcome = run_sast([unsupported], tmp_path / "unsupported")
    assert outcome.findings == []
    assert outcome.tools == {}
    assert [d.code for d in outcome.diagnostics] == ["UNSUPPORTED_LANGUAGE"]
    assert outcome.diagnostics[0].file_id == "rb-1"


def test_missing_semgrep_binary_becomes_diagnostic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    missing = tmp_path / "no-such-semgrep-binary.exe"
    monkeypatch.setenv("SEMGREP_BIN", str(missing))

    outcome = run_sast([_js_file()], tmp_path / "work")

    assert outcome.findings == []
    assert len(outcome.diagnostics) == 1
    diagnostic = outcome.diagnostics[0]
    assert diagnostic.code == "TOOL_MISSING"
    assert diagnostic.severity == "error"
    assert diagnostic.details["tool"] == "semgrep"
    status = outcome.tools["semgrep"]
    assert status.ok is False
    assert status.rerun is False
    assert status.version is None
    assert status.error


def test_missing_bandit_becomes_diagnostic(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(bandit_adapter, "bandit_available", lambda: False)

    outcome = run_sast([_py_file()], tmp_path / "work")

    assert outcome.findings == []
    assert len(outcome.diagnostics) == 1
    diagnostic = outcome.diagnostics[0]
    assert diagnostic.code == "TOOL_MISSING"
    assert diagnostic.severity == "error"
    assert diagnostic.details["tool"] == "bandit"
    status = outcome.tools["bandit"]
    assert status.ok is False
    assert status.rerun is False
    assert status.version is None
    assert status.error


@pytest.mark.parametrize(
    ("result", "expected_code"),
    [
        (
            CommandResult(None, "", "", True, "timed out after 45s"),
            "TOOL_TIMEOUT",
        ),
        (
            CommandResult(None, "", "", False, "could not start process"),
            "TOOL_FAILED",
        ),
        (
            CommandResult(2, "", "semgrep crashed", False, None),
            "TOOL_FAILED",
        ),
        (
            CommandResult(0, "{not valid json", "", False, None),
            "TOOL_OUTPUT_INVALID",
        ),
        (
            CommandResult(0, json.dumps({"unexpected": True}), "", False, None),
            "TOOL_OUTPUT_INVALID",
        ),
        (
            CommandResult(
                2,
                json.dumps(
                    {
                        "results": [],
                        "errors": [{"message": "Invalid rule configuration"}],
                        "paths": {"scanned": []},
                    }
                ),
                "",
                False,
                None,
            ),
            "TOOL_FAILED",
        ),
    ],
)
def test_semgrep_failures_become_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    result: CommandResult,
    expected_code: str,
) -> None:
    monkeypatch.setattr(semgrep_adapter, "resolve_semgrep_binary", lambda _: "semgrep")
    monkeypatch.setattr(semgrep_adapter, "run_command", lambda *a, **k: result)

    outcome = run_sast([_js_file()], tmp_path / "work")

    assert outcome.findings == []
    assert [d.code for d in outcome.diagnostics] == [expected_code]
    diagnostic = outcome.diagnostics[0]
    assert diagnostic.severity == "error"
    assert diagnostic.details["tool"] == "semgrep"
    status = outcome.tools["semgrep"]
    assert status.ok is False
    assert status.rerun is True
    assert status.error


@pytest.mark.parametrize(
    ("result", "expected_code"),
    [
        (
            CommandResult(None, "", "", True, "timed out after 45s"),
            "TOOL_TIMEOUT",
        ),
        (
            CommandResult(None, "", "", False, "could not start process"),
            "TOOL_FAILED",
        ),
        (
            CommandResult(2, "", "bandit crashed", False, None),
            "TOOL_FAILED",
        ),
        (
            CommandResult(0, "", "bandit failed", False, None),
            "TOOL_FAILED",
        ),
        (
            CommandResult(0, "not json at all", "", False, None),
            "TOOL_OUTPUT_INVALID",
        ),
        (
            CommandResult(0, json.dumps({"results": "nope"}), "", False, None),
            "TOOL_OUTPUT_INVALID",
        ),
    ],
)
def test_bandit_failures_become_diagnostics(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    result: CommandResult,
    expected_code: str,
) -> None:
    monkeypatch.setattr(bandit_adapter, "bandit_available", lambda: True)
    monkeypatch.setattr(bandit_adapter, "run_command", lambda *a, **k: result)

    outcome = run_sast([_py_file()], tmp_path / "work")

    assert outcome.findings == []
    assert [d.code for d in outcome.diagnostics] == [expected_code]
    diagnostic = outcome.diagnostics[0]
    assert diagnostic.severity == "error"
    assert diagnostic.details["tool"] == "bandit"
    status = outcome.tools["bandit"]
    assert status.ok is False
    assert status.rerun is True
    assert status.error


def test_semgrep_bom_output_is_parsed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(semgrep_adapter, "resolve_semgrep_binary", lambda _: "semgrep")
    stdout = "\ufeff" + json.dumps(
        {"results": [], "errors": [], "paths": {"scanned": []}}
    )
    monkeypatch.setattr(
        semgrep_adapter,
        "run_command",
        lambda *a, **k: CommandResult(0, stdout, "", False, None),
    )

    outcome = run_sast([_js_file()], tmp_path / "work")

    assert outcome.tools["semgrep"].ok is True
    assert outcome.diagnostics == []
