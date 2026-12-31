"""Semgrep OSS adapter for JS/TS/C/C++ using bundled local rules."""

from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Sequence

from app.analysis.sast.config import SastSettings
from app.analysis.sast.explanations import Explanation, load_explanations, resolve_explanation
from app.analysis.sast.normalize import (
    extract_source_evidence,
    map_semgrep_confidence,
    map_semgrep_severity,
    normalise_cwe,
)
from app.analysis.sast.runner import run_command
from app.analysis.sast.staging import StagedFile, lookup_path
from app.analysis.sast.types import AnalysisDiagnostic, RawFinding, ToolStatus

# Bound Semgrep resources for small containers (Render free tier: 0.1 CPU,
# 512 MB). Semgrep otherwise defaults to one worker per logical core (which
# can be many on shared hosts) and an unbounded memory budget.
SEMGREP_JOBS = "1"
SEMGREP_MAX_MEMORY_MB = "256"


def resolve_semgrep_binary(configured: str) -> str | None:
    raw = (configured or "").strip()
    if not raw:
        return None
    candidate = Path(raw).expanduser()
    looks_like_path = (
        candidate.is_absolute()
        or candidate.parent != Path(".")
        or os.sep in raw
        or "/" in raw
        or "\\" in raw
    )
    if looks_like_path:
        if candidate.is_file():
            return str(candidate.resolve())
        return None

    found = shutil.which(raw)
    if found:
        return found

    # Fall back to the venv/environment running this process.
    exe_dir = Path(sys.executable).parent
    suffixes = ("", ".exe", ".cmd", ".bat") if os.name == "nt" else ("",)
    for suffix in suffixes:
        local = exe_dir / f"{raw}{suffix}"
        if local.is_file():
            return str(local)
    return None


def semgrep_version() -> str | None:
    try:
        return importlib.metadata.version("semgrep")
    except importlib.metadata.PackageNotFoundError:
        return None


def normalise_check_id(check_id: str) -> str:
    """Strip the config-path prefix Semgrep adds to local rule ids."""

    raw = (check_id or "").strip()
    index = raw.find("cg.")
    if index >= 0:
        return raw[index:]
    return raw


def _int_or_none(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return int(value)


def _parse_result(
    raw: Any,
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    explanations: dict[str, Explanation],
) -> RawFinding | None:
    if not isinstance(raw, dict):
        return None
    path_value = raw.get("path")
    if not isinstance(path_value, str) or not path_value:
        return None
    staged = lookup_path(path_value, by_path, workdir=workdir)
    if staged is None:
        return None

    check_id_raw = str(raw.get("check_id") or "").strip()
    if not check_id_raw:
        return None
    rule_id = normalise_check_id(check_id_raw)
    extra = raw.get("extra") if isinstance(raw.get("extra"), dict) else {}
    metadata_in = extra.get("metadata") if isinstance(extra.get("metadata"), dict) else {}
    tool_message = str(extra.get("message") or "").strip()
    title_hint = metadata_in.get("title") if isinstance(metadata_in.get("title"), str) else None
    explanation = resolve_explanation(
        explanations,
        rule_id,
        tool_message,
        title_hint=title_hint,
        tool="semgrep",
    )
    message = tool_message or explanation.title

    start = raw.get("start") if isinstance(raw.get("start"), dict) else {}
    end = raw.get("end") if isinstance(raw.get("end"), dict) else {}
    start_line = _int_or_none(start.get("line"))
    end_line = _int_or_none(end.get("line"))
    start_col = _int_or_none(start.get("col"))
    end_col = _int_or_none(end.get("col"))
    evidence = extract_source_evidence(staged.source, start_line, end_line)

    severity_raw = str(extra.get("severity") or "")
    metadata: dict[str, Any] = {
        "tool": "semgrep",
        "check_id": rule_id,
        "path": staged.source.filename,
        "filename": staged.source.filename,
        "file_id": staged.source.id,
        "language": staged.source.language,
        "semgrep_severity": severity_raw,
    }
    if isinstance(metadata_in.get("category"), str):
        metadata["category"] = metadata_in["category"]
    cwe_raw = metadata_in.get("cwe")
    normalised_cwe = normalise_cwe(cwe_raw)
    if cwe_raw is not None:
        metadata["cwe"] = cwe_raw
    confidence_raw = metadata_in.get("confidence")
    if isinstance(confidence_raw, str) and confidence_raw.strip():
        metadata["confidence"] = confidence_raw.strip().lower()
    references = metadata_in.get("references")
    if isinstance(references, (list, str)):
        metadata["references"] = references
    if isinstance(metadata_in.get("title"), str):
        metadata["title"] = metadata_in["title"]
    if isinstance(raw.get("check_id"), str):
        metadata["raw_check_id"] = raw["check_id"]

    return RawFinding(
        source="semgrep",
        rule_id=rule_id,
        title=explanation.title,
        message=message,
        explanation=explanation.explanation,
        remediation=explanation.remediation,
        cwe=normalised_cwe,
        severity=map_semgrep_severity(severity_raw),
        confidence=map_semgrep_confidence(confidence_raw),
        start_line=start_line,
        end_line=end_line,
        start_col=start_col,
        end_col=end_col,
        evidence=evidence,
        metadata=metadata,
    )


def parse_semgrep_output(
    payload: Any,
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    explanations: dict[str, Explanation],
) -> list[RawFinding]:
    if not isinstance(payload, dict):
        raise ValueError("semgrep output must be a JSON object")
    results = payload.get("results")
    if not isinstance(results, list):
        raise ValueError("semgrep output has no results list")
    findings: list[RawFinding] = []
    for raw in results:
        finding = _parse_result(raw, by_path, workdir=workdir, explanations=explanations)
        if finding is not None:
            findings.append(finding)
    return findings


def run_semgrep(
    staged_files: Sequence[StagedFile],
    by_path: dict[str, StagedFile],
    *,
    workdir: Path,
    settings: SastSettings,
    explanations: dict[str, Explanation] | None = None,
) -> tuple[list[RawFinding], list[AnalysisDiagnostic], ToolStatus]:
    binary = resolve_semgrep_binary(settings.semgrep_bin)
    if binary is None:
        message = f"Semgrep binary not found: {settings.semgrep_bin!r}"
        diagnostic = AnalysisDiagnostic(
            code="TOOL_MISSING",
            severity="error",
            message=message,
            details={"tool": "semgrep", "semgrep_bin": settings.semgrep_bin},
        )
        return [], [diagnostic], ToolStatus(
            rerun=False, ok=False, version=None, error=message
        )

    if explanations is None:
        explanations = load_explanations(settings.explanations_dir)

    argv = [
        binary,
        "--config",
        str(settings.semgrep_rules_dir),
        "--json",
        "--metrics=off",
        "--disable-version-check",
        f"--jobs={SEMGREP_JOBS}",
        f"--max-memory={SEMGREP_MAX_MEMORY_MB}",
        *[str(item.path) for item in staged_files],
    ]
    result = run_command(
        argv,
        cwd=workdir,
        workdir=workdir,
        timeout=settings.tool_timeout_seconds,
        binary=binary,
    )
    version = semgrep_version()

    if result.timed_out:
        message = result.error or "Semgrep timed out"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_TIMEOUT",
                severity="error",
                message=f"Semgrep timed out: {message}",
                details={"tool": "semgrep", "timeout_seconds": settings.tool_timeout_seconds},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=message)

    if result.error is not None:
        return [], [
            AnalysisDiagnostic(
                code="TOOL_FAILED",
                severity="error",
                message=f"Semgrep could not be started: {result.error}",
                details={"tool": "semgrep"},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=result.error)

    stdout = result.stdout.lstrip("\ufeff").strip()
    if not stdout:
        detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_FAILED",
                severity="error",
                message=f"Semgrep failed: {detail}",
                details={"tool": "semgrep", "returncode": result.returncode},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=detail)

    try:
        payload = json.loads(stdout)
        if not isinstance(payload, dict) or not isinstance(payload.get("results"), list):
            raise ValueError("semgrep output has no results list")
        errors_in_payload = payload.get("errors")
        if (
            isinstance(errors_in_payload, list)
            and errors_in_payload
            and (
                result.returncode not in (0, 1)
                or not payload.get("results")
                or not payload.get("paths", {}).get("scanned")
            )
        ):
            first = errors_in_payload[0]
            message = (
                str(first.get("message"))
                if isinstance(first, dict) and first.get("message")
                else "semgrep reported configuration or scan errors"
            )
            detail = f"Semgrep scan error: {message}"
            return [], [
                AnalysisDiagnostic(
                    code="TOOL_FAILED",
                    severity="error",
                    message=detail,
                    details={
                        "tool": "semgrep",
                        "returncode": result.returncode,
                        "errors": len(errors_in_payload),
                    },
                )
            ], ToolStatus(rerun=True, ok=False, version=version, error=detail)
        findings = parse_semgrep_output(
            payload, by_path, workdir=workdir, explanations=explanations
        )
    except (ValueError, TypeError, json.JSONDecodeError) as exc:
        detail = f"invalid Semgrep JSON output: {exc}"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_OUTPUT_INVALID",
                severity="error",
                message=detail,
                details={"tool": "semgrep", "returncode": result.returncode},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=detail)

    if result.returncode not in (0, 1) and not findings:
        detail = (result.stderr or "").strip() or f"exit code {result.returncode}"
        return [], [
            AnalysisDiagnostic(
                code="TOOL_FAILED",
                severity="error",
                message=f"Semgrep failed: {detail}",
                details={"tool": "semgrep", "returncode": result.returncode},
            )
        ], ToolStatus(rerun=True, ok=False, version=version, error=detail)

    return findings, [], ToolStatus(rerun=True, ok=True, version=version, error=None)


__all__ = [
    "normalise_check_id",
    "parse_semgrep_output",
    "resolve_semgrep_binary",
    "run_semgrep",
    "semgrep_version",
]
