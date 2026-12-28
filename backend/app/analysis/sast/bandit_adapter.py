"""Bandit adapter: Python files only, JSON output, normalized findings."""

from __future__ import annotations

import importlib.metadata
import importlib.util
import json
import re
import sys
from pathlib import Path
from typing import Any, Sequence

from app.analysis.sast.config import SastSettings
from app.analysis.sast.explanations import Explanation, load_explanations, resolve_explanation
from app.analysis.sast.normalize import (
    extract_source_evidence,
    map_bandit_confidence,
    map_bandit_severity,
    normalise_cwe,
)
from app.analysis.sast.runner import run_command
from app.analysis.sast.staging import StagedFile, lookup_path
from app.analysis.sast.types import AnalysisDiagnostic, RawFinding, ToolStatus

_CODE_LINE = re.compile(r"^\s*(\d+)[ \t]?(.*)$")


def bandit_available() -> bool:
    try:
        return importlib.util.find_spec("bandit") is not None
    except (ImportError, ValueError):
        return False


def bandit_version() -> str | None:
    if not bandit_available():
        return None
    try:
        return importlib.metadata.version("bandit")
    except importlib.metadata.PackageNotFoundError:
        return None


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _line_range_bounds(result: dict[str, Any]) -> tuple[int | None, int | None]:
    line_number = _int_or_none(result.get("line_number"))
    raw_range = result.get("line_range")
    values: list[int] = []
    if isinstance(raw_range, list):
        for item in raw_range:
            parsed = _int_or_none(item)
            if parsed is not None:
                values.append(parsed)
    if line_number is None and values:
        line_number = min(values)
    if line_number is None:
        return None, None
    candidates = [line_number, *values]
    return line_number, max(candidates)


def _evidence_from_code(code: Any, line_number: int | None) -> str | None:
    if not isinstance(code, str) or not code:
        return None
    if line_number is not None:
        for raw_line in code.splitlines():
            match = _CODE_LINE.match(raw_line)
            if match and int(match.group(1)) == line_number:
                from app.analysis.sast.normalize import truncate_evidence

                return truncate_evidence(match.group(2))
    from app.analysis.sast.normalize import truncate_evidence

    return truncate_evidence(code)


def _parse_result(
    raw: Any,
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    explanations: dict[str, Explanation],
) -> RawFinding | None:
    if not isinstance(raw, dict):
        return None
    filename = raw.get("filename")
    if not isinstance(filename, str) or not filename:
        return None
    staged = lookup_path(filename, by_path, workdir=workdir)
    if staged is None:
        return None

    test_id = str(raw.get("test_id") or "").strip()
    if not test_id:
        return None
    test_name = str(raw.get("test_name") or "").strip()
    issue_text = str(raw.get("issue_text") or "").strip()
    explanation = resolve_explanation(
        explanations,
        test_id,
        issue_text,
        title_hint=test_name or test_id,
        tool="bandit",
    )
    message = issue_text or explanation.title
    start_line, end_line = _line_range_bounds(raw)
    col_offset = _int_or_none(raw.get("col_offset"))
    end_col_offset = _int_or_none(raw.get("end_col_offset"))
    start_col = col_offset + 1 if col_offset is not None else None
    end_col = end_col_offset + 1 if end_col_offset is not None else None

    evidence = extract_source_evidence(staged.source, start_line, end_line)
    if evidence is None:
        evidence = _evidence_from_code(raw.get("code"), start_line)

    issue_severity = str(raw.get("issue_severity") or "")
    issue_confidence = str(raw.get("issue_confidence") or "")
    metadata: dict[str, Any] = {
        "tool": "bandit",
        "test_id": test_id,
        "test_name": test_name,
        "issue_severity": issue_severity,
        "issue_confidence": issue_confidence,
        "file_id": staged.source.id,
        "filename": staged.source.filename,
        "language": staged.source.language,
    }
    more_info = raw.get("more_info")
    if isinstance(more_info, str) and more_info:
        metadata["more_info"] = more_info
    line_range = raw.get("line_range")
    if isinstance(line_range, list) and line_range:
        metadata["line_range"] = [v for v in line_range if isinstance(v, int)]

    return RawFinding(
        source="bandit",
        rule_id=test_id,
        title=explanation.title,
        message=message,
        explanation=explanation.explanation,
        remediation=explanation.remediation,
        cwe=normalise_cwe(raw.get("issue_cwe")),
        severity=map_bandit_severity(issue_severity),
        confidence=map_bandit_confidence(issue_confidence),
        start_line=start_line,
        end_line=end_line,
        start_col=start_col,
        end_col=end_col,
        evidence=evidence,
        metadata=metadata,
    )


def parse_bandit_output(
    payload: Any,
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    explanations: dict[str, Explanation],
) -> list[RawFinding]:
    if not isinstance(payload, dict):
        raise ValueError("bandit output must be a JSON object")
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("bandit output has no results list")
    findings: list[RawFinding] = []
    for raw in results:
        finding = _parse_result(raw, by_path, workdir=workdir, explanations=explanations)
        if finding is not None:
            findings.append(finding)
    return findings


def run_bandit(
    staged_files: Sequence[StagedFile],
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    settings: SastSettings,
    explanations: dict[str, Explanation] | None = None,
) -> tuple[list[RawFinding], list[AnalysisDiagnostic], ToolStatus]:
    if not bandit_available():
        message = f"Bandit is not available in {sys.executable}"
        diagnostic = AnalysisDiagnostic(
            code="TOOL_MISSING",
            severity="error",
            message=message,
            details={"tool": "bandit"},
        )
        return [], [diagnostic], ToolStatus(
            rerun=False, ok=False, version=None, error=message
        )

    if explanations is None:
        explanations = load_explanations(settings.explanations_dir)

    argv = [
        sys.executable,
        "-m",
        "bandit",
        "-f",
        "json",
        "--exit-zero",
        *[str(item.path) for item in staged_files],
    ]
    result = run_command(
        argv,
        cwd=workdir,
        workdir=workdir,
        timeout=settings.tool_timeout_seconds,
        binary=sys.executable,
    )
    version = bandit_version()

    if result.timed_out:
        message = result.error or "Bandit timed out"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_TIMEOUT",
                severity="error",
                message=f"Bandit timed out: {message}",
                details={"tool": "bandit", "timeout_seconds": settings.tool_timeout_seconds},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=message)

    if result.error is not None:
        return [], [
            AnalysisDiagnostic(
                code="TOOL_FAILED",
                severity="error",
                message=f"Bandit could not be started: {result.error}",
                details={"tool": "bandit"},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=result.error)

    stdout = result.stdout.lstrip("\ufeff").strip()
    if not stdout:
        detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_FAILED",
                severity="error",
                message=f"Bandit failed: {detail}",
                details={"tool": "bandit", "returncode": result.returncode},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=detail)

    try:
        payload = json.loads(stdout)
        findings = parse_bandit_output(
            payload, by_path, workdir=workdir, explanations=explanations
        )
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        detail = f"invalid Bandit JSON output: {exc}"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_OUTPUT_INVALID",
                severity="error",
                message=detail,
                details={"tool": "bandit", "returncode": result.returncode},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=detail)

    return findings, [], ToolStatus(rerun=True, ok=True, version=version, error=None)


__all__ = [
    "bandit_available",
    "bandit_version",
    "parse_bandit_output",
    "run_bandit",
]
