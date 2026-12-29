"""Scan summary computation and terminal status rules (owner W3).

Contract: ``docs/workstreams.md`` A2.3/A2.4 and ``docs/contracts/api.md``.

The summary stored in ``scans.summary`` is always a complete ``ScanSummary``
object.  Before the worker finishes it is the zero-filled initial summary built
by :func:`build_initial_summary`; :func:`compute_summary` rewrites it from the
final database rows.  :func:`normalize_summary` defensively fills missing keys
so old or incomplete rows can still be returned by the read API.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import Enum
from typing import Any

from app.analysis.cag import CAG_DEFAULT_MODE
from app.models import RiskBand, ScanStatus
from app.schemas.common import (
    FindingSource,
    GraphMode,
    Language,
    ScanStage,
    Severity,
)

SEVERITY_KEYS: tuple[str, ...] = tuple(item.value for item in Severity)
SOURCE_KEYS: tuple[str, ...] = tuple(item.value for item in FindingSource)
BAND_KEYS: tuple[str, ...] = tuple(item.value for item in RiskBand)
LANGUAGE_KEYS: tuple[str, ...] = tuple(item.value for item in Language)
GRAPH_MODES: tuple[str, ...] = tuple(item.value for item in GraphMode)
DIAGNOSTIC_SEVERITIES: tuple[str, ...] = ("info", "warning", "error")
STAGE_VALUES: tuple[str, ...] = tuple(item.value for item in ScanStage)


def _enum_value(value: Any, default: str | None = None) -> str | None:
    """Return the string value for enums/plain strings, else ``default``."""
    if isinstance(value, Enum):
        value = value.value
    if isinstance(value, str):
        return value
    return default


def _valid_graph_mode(value: Any, default: str = CAG_DEFAULT_MODE) -> str:
    resolved = _enum_value(value)
    if resolved in GRAPH_MODES:
        return resolved
    fallback = _enum_value(default)
    return fallback if fallback in GRAPH_MODES else CAG_DEFAULT_MODE


def _nonneg_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value if value >= 0 else default
    if isinstance(value, float) and value.is_integer():
        return int(value) if value >= 0 else default
    if isinstance(value, str):
        try:
            parsed = int(value, 10)
        except ValueError:
            return default
        return parsed if parsed >= 0 else default
    return default


def _zero_counts(keys: Sequence[str]) -> dict[str, int]:
    return {key: 0 for key in keys}


def make_diagnostic(
    code: str,
    message: str,
    *,
    severity: str = "warning",
    stage: Any = "detecting",
    file_id: str | None = None,
    filename: str | None = None,
    function_name: str | None = None,
    details: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a canonical ``Diagnostic`` dictionary."""
    resolved_severity = _enum_value(severity, "warning")
    if resolved_severity not in DIAGNOSTIC_SEVERITIES:
        resolved_severity = "warning"
    resolved_stage = _enum_value(stage, "detecting")
    if resolved_stage not in STAGE_VALUES:
        resolved_stage = "detecting"
    return {
        "code": str(code),
        "severity": resolved_severity,
        "stage": resolved_stage,
        "message": str(message),
        "file_id": str(file_id) if file_id is not None else None,
        "filename": str(filename) if filename is not None else None,
        "function_name": str(function_name) if function_name is not None else None,
        "details": dict(details) if isinstance(details, Mapping) else None,
    }


def _normalize_diagnostic(raw: Any) -> dict[str, Any] | None:
    if not isinstance(raw, Mapping):
        return None
    code = raw.get("code")
    message = raw.get("message")
    if not isinstance(code, str) or not code.strip():
        return None
    if not isinstance(message, str):
        return None
    severity = _enum_value(raw.get("severity"), "warning")
    if severity not in DIAGNOSTIC_SEVERITIES:
        severity = "warning"
    stage = _enum_value(raw.get("stage"), "detecting")
    if stage not in STAGE_VALUES:
        stage = "detecting"
    details = raw.get("details")
    file_id = raw.get("file_id")
    filename = raw.get("filename")
    function_name = raw.get("function_name")
    return {
        "code": code,
        "severity": severity,
        "stage": stage,
        "message": message,
        "file_id": str(file_id) if isinstance(file_id, (str, int)) else None,
        "filename": filename if isinstance(filename, str) else None,
        "function_name": function_name if isinstance(function_name, str) else None,
        "details": dict(details) if isinstance(details, Mapping) else None,
    }


def _dedupe_diagnostics(items: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for item in items:
        key = (
            item.get("code"),
            item.get("severity"),
            item.get("stage"),
            item.get("message"),
            item.get("file_id"),
            item.get("filename"),
            item.get("function_name"),
            repr(item.get("details")),
        )
        if key in seen:
            continue
        seen.add(key)
        result.append(item)
    return result


def normalize_diagnostics(raw: Any) -> list[dict[str, Any]]:
    """Normalize a raw list of diagnostics into canonical dictionaries."""
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    items: list[dict[str, Any]] = []
    for item in raw:
        normalized = _normalize_diagnostic(item)
        if normalized is not None:
            items.append(normalized)
    return _dedupe_diagnostics(items)


def empty_summary(*, graph_mode: Any = CAG_DEFAULT_MODE) -> dict[str, Any]:
    """Return a complete zero-filled ``ScanSummary`` dictionary."""
    return {
        "files_total": 0,
        "files_scanned": 0,
        "files_skipped": 0,
        "findings_total": 0,
        "findings_by_severity": _zero_counts(SEVERITY_KEYS),
        "findings_by_source": _zero_counts(SOURCE_KEYS),
        "findings_by_language": {},
        "top_cwes": [],
        "functions_total": 0,
        "functions_scored": 0,
        "functions_skipped": 0,
        "functions_failed": 0,
        "functions_by_band": _zero_counts(BAND_KEYS),
        "findings_capped": False,
        "graph_mode": _valid_graph_mode(graph_mode),
        "diagnostics": [],
    }


def build_initial_summary(
    *,
    files_scanned: int,
    files_skipped: int = 0,
    diagnostics: Sequence[Mapping[str, Any]] = (),
    graph_mode: Any = CAG_DEFAULT_MODE,
) -> dict[str, Any]:
    """Build the initial zero-filled summary stored at intake time."""
    scanned = max(int(files_scanned), 0)
    skipped = max(int(files_skipped), 0)
    summary = empty_summary(graph_mode=graph_mode)
    summary["files_total"] = scanned + skipped
    summary["files_scanned"] = scanned
    summary["files_skipped"] = skipped
    normalized: list[dict[str, Any]] = []
    for raw in diagnostics:
        item = _normalize_diagnostic(raw)
        if item is not None:
            normalized.append(item)
    summary["diagnostics"] = _dedupe_diagnostics(normalized)
    return summary


def _normalize_counts(raw: Any, keys: Sequence[str]) -> dict[str, int]:
    source = raw if isinstance(raw, Mapping) else {}
    return {key: _nonneg_int(source.get(key), 0) for key in keys}


def _normalize_language_counts(raw: Any) -> dict[str, int]:
    if not isinstance(raw, Mapping):
        return {}
    result: dict[str, int] = {}
    for key in LANGUAGE_KEYS:
        if key in raw:
            count = _nonneg_int(raw.get(key), 0)
            if count > 0:
                result[key] = count
    return result


def _normalize_top_cwes(raw: Any) -> list[dict[str, Any]]:
    if not isinstance(raw, Sequence) or isinstance(raw, (str, bytes)):
        return []
    result: list[dict[str, Any]] = []
    for item in raw:
        if isinstance(item, Mapping):
            cwe = item.get("cwe")
            count = _nonneg_int(item.get("count"), 0)
        else:
            cwe = getattr(item, "cwe", None)
            count = _nonneg_int(getattr(item, "count", 0), 0)
        if isinstance(cwe, str) and cwe and count > 0:
            result.append({"cwe": cwe, "count": count})
        if len(result) >= 10:
            break
    return result


def normalize_summary(
    raw: Any, *, graph_mode: Any = None
) -> dict[str, Any]:
    """Return a complete valid summary, filling missing keys defensively."""
    default_mode = graph_mode if graph_mode is not None else CAG_DEFAULT_MODE
    summary = empty_summary(graph_mode=default_mode)
    if not isinstance(raw, Mapping):
        return summary

    for key in (
        "files_total",
        "files_scanned",
        "files_skipped",
        "findings_total",
        "functions_total",
        "functions_scored",
        "functions_skipped",
        "functions_failed",
    ):
        if key in raw:
            summary[key] = _nonneg_int(raw.get(key), 0)
    summary["findings_by_severity"] = _normalize_counts(
        raw.get("findings_by_severity"), SEVERITY_KEYS
    )
    summary["findings_by_source"] = _normalize_counts(
        raw.get("findings_by_source"), SOURCE_KEYS
    )
    summary["findings_by_language"] = _normalize_language_counts(
        raw.get("findings_by_language")
    )
    summary["top_cwes"] = _normalize_top_cwes(raw.get("top_cwes"))
    summary["functions_by_band"] = _normalize_counts(
        raw.get("functions_by_band"), BAND_KEYS
    )
    capped = raw.get("findings_capped")
    summary["findings_capped"] = capped if isinstance(capped, bool) else False
    if raw.get("graph_mode") is not None:
        summary["graph_mode"] = _valid_graph_mode(
            raw.get("graph_mode"), _valid_graph_mode(default_mode)
        )
    raw_diags = raw.get("diagnostics")
    summary["diagnostics"] = normalize_diagnostics(raw_diags)
    return summary


def top_cwes(findings: Sequence[Any]) -> list[dict[str, Any]]:
    """Count non-null CWEs; count descending, then CWE ascending, max 10."""
    counts: dict[str, int] = {}
    for finding in findings:
        if isinstance(finding, Mapping):
            cwe = finding.get("cwe")
        else:
            cwe = getattr(finding, "cwe", None)
        if isinstance(cwe, str) and cwe.strip():
            counts[cwe] = counts.get(cwe, 0) + 1
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:10]
    return [{"cwe": cwe, "count": count} for cwe, count in ordered]


def _field(obj: Any, name: str) -> Any:
    if isinstance(obj, Mapping):
        return obj.get(name)
    return getattr(obj, name, None)


def _tool_ok(tool: Any) -> bool:
    if isinstance(tool, Mapping):
        return bool(tool.get("ok"))
    return bool(getattr(tool, "ok", False))


def determine_terminal_status(
    summary: Mapping[str, Any], *, usable_output: bool
) -> ScanStatus:
    """Apply the A2.3 terminal status rule to a computed summary."""
    if not usable_output:
        return ScanStatus.failed
    diagnostics = summary.get("diagnostics") or []
    has_problem_diagnostic = any(
        isinstance(item, Mapping)
        and item.get("severity") in ("warning", "error")
        for item in diagnostics
    )
    if (
        has_problem_diagnostic
        or _nonneg_int(summary.get("files_skipped"), 0) > 0
        or _nonneg_int(summary.get("functions_skipped"), 0) > 0
        or _nonneg_int(summary.get("functions_failed"), 0) > 0
        or bool(summary.get("findings_capped"))
    ):
        return ScanStatus.partial
    return ScanStatus.completed


def compute_summary(
    *,
    files: Sequence[Any] = (),
    findings: Sequence[Any] = (),
    functions: Sequence[Any] = (),
    files_skipped: int | None = None,
    existing_summary: Mapping[str, Any] | None = None,
    extra_diagnostics: Sequence[Mapping[str, Any]] = (),
    findings_capped: bool = False,
    graph_mode: Any = None,
    tools: Mapping[str, Any] | None = None,
    usable_output: bool | None = None,
) -> tuple[dict[str, Any], ScanStatus]:
    """Build the terminal summary from DB rows and scan-level diagnostics.

    Returns ``(summary, status)`` where ``status`` is ``completed``,
    ``partial`` or ``failed`` per the terminal status rule.
    """
    existing = normalize_summary(
        existing_summary or {}, graph_mode=graph_mode or CAG_DEFAULT_MODE
    )
    resolved_mode = _valid_graph_mode(
        graph_mode if graph_mode is not None else existing["graph_mode"]
    )
    summary = empty_summary(graph_mode=resolved_mode)

    file_languages: dict[str, str] = {}
    for scan_file in files:
        file_id = _field(scan_file, "id")
        language = _enum_value(_field(scan_file, "language"))
        if file_id is not None and language in LANGUAGE_KEYS:
            file_languages[str(file_id)] = language

    scanned = len(files)
    skipped = (
        max(int(files_skipped), 0)
        if files_skipped is not None
        else _nonneg_int(existing.get("files_skipped"), 0)
    )
    summary["files_scanned"] = scanned
    summary["files_skipped"] = skipped
    summary["files_total"] = scanned + skipped

    summary["findings_total"] = len(findings)
    for finding in findings:
        severity = _enum_value(_field(finding, "severity"))
        if severity in summary["findings_by_severity"]:
            summary["findings_by_severity"][severity] += 1
        source = _enum_value(_field(finding, "source"))
        if source in summary["findings_by_source"]:
            summary["findings_by_source"][source] += 1
        file_id = _field(finding, "file_id")
        language = file_languages.get(str(file_id)) if file_id is not None else None
        if language is not None:
            summary["findings_by_language"][language] = (
                summary["findings_by_language"].get(language, 0) + 1
            )
    summary["top_cwes"] = top_cwes(findings)
    summary["findings_capped"] = bool(findings_capped) or bool(
        existing.get("findings_capped")
    )

    summary["functions_total"] = len(functions)
    for function in functions:
        status = _enum_value(_field(function, "status"))
        if status == "scored":
            summary["functions_scored"] += 1
        elif status == "skipped":
            summary["functions_skipped"] += 1
        elif status == "failed":
            summary["functions_failed"] += 1
        band = _enum_value(_field(function, "risk_band"))
        if band in summary["functions_by_band"]:
            summary["functions_by_band"][band] += 1

    collected: list[dict[str, Any]] = []
    for item in existing.get("diagnostics", []):
        normalized = _normalize_diagnostic(item)
        if normalized is not None:
            collected.append(normalized)
    for item in extra_diagnostics:
        normalized = _normalize_diagnostic(item)
        if normalized is not None:
            collected.append(normalized)
    for function in functions:
        for item in _field(function, "diagnostics") or []:
            normalized = _normalize_diagnostic(item)
            if normalized is not None:
                collected.append(normalized)
    summary["diagnostics"] = _dedupe_diagnostics(collected)

    if usable_output is None:
        sast_usable = False
        if tools is not None:
            sast_usable = any(_tool_ok(tool) for tool in tools.values())
        if findings:
            sast_usable = True
        cag_usable = False
        for function in functions:
            status = _enum_value(_field(function, "status"))
            if _field(function, "graph") is not None or status == "scored":
                cag_usable = True
                break
        usable_output = sast_usable or cag_usable

    status = determine_terminal_status(summary, usable_output=bool(usable_output))
    return summary, status


# W0 placeholder name kept as an alias for callers written against the stub.
build_summary = compute_summary


__all__ = [
    "BAND_KEYS",
    "DIAGNOSTIC_SEVERITIES",
    "LANGUAGE_KEYS",
    "SEVERITY_KEYS",
    "SOURCE_KEYS",
    "STAGE_VALUES",
    "build_initial_summary",
    "build_summary",
    "compute_summary",
    "determine_terminal_status",
    "empty_summary",
    "make_diagnostic",
    "normalize_diagnostics",
    "normalize_summary",
    "top_cwes",
]
