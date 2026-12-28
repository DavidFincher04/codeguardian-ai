"""Severity mapping, evidence extraction, deterministic ordering and capping."""

from __future__ import annotations

from typing import Iterable, Sequence

from app.analysis.sast.types import RawFinding, SourceFile

SEVERITY_ORDER: dict[str, int] = {
    "critical": 0,
    "high": 1,
    "medium": 2,
    "low": 3,
    "info": 4,
}

BANDIT_SEVERITY: dict[str, str] = {
    "HIGH": "high",
    "MEDIUM": "medium",
    "LOW": "low",
}

SEMGREP_SEVERITY: dict[str, str] = {
    "CRITICAL": "critical",
    "ERROR": "high",
    "WARNING": "medium",
    "INFO": "low",
}

CONFIDENCE_VALUES = {"high", "medium", "low"}

MAX_EVIDENCE_CHARS = 400


def map_bandit_severity(value: str | None) -> str:
    return BANDIT_SEVERITY.get((value or "").strip().upper(), "low")


def map_bandit_confidence(value: str | None) -> str | None:
    mapped = (value or "").strip().lower()
    return mapped if mapped in CONFIDENCE_VALUES else None


def map_semgrep_severity(value: str | None) -> str:
    return SEMGREP_SEVERITY.get((value or "").strip().upper(), "low")


def map_semgrep_confidence(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    mapped = value.strip().lower()
    return mapped if mapped in CONFIDENCE_VALUES else None


def normalise_cwe(value: object) -> str | None:
    """Return a CWE string from tool metadata without inventing one."""

    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        for item in value:
            result = normalise_cwe(item)
            if result:
                return result
        return None
    if isinstance(value, dict):
        raw_id = value.get("id")
        if isinstance(raw_id, (int, str)) and str(raw_id).strip():
            digits = str(raw_id).strip()
            if digits.isdigit():
                return f"CWE-{int(digits)}"
            return digits if digits.upper().startswith("CWE-") else f"CWE-{digits.upper()}"
        return None
    if isinstance(value, str):
        raw = value.strip()
        if not raw:
            return None
        upper = raw.upper()
        if upper.startswith("CWE-"):
            return "CWE-" + raw[4:].strip()
        if raw.isdigit():
            return f"CWE-{int(raw)}"
        return None
    if isinstance(value, int) and not isinstance(value, bool):
        return f"CWE-{value}"
    return None


def truncate_evidence(text: str | None, limit: int = MAX_EVIDENCE_CHARS) -> str | None:
    if text is None:
        return None
    cleaned = text.rstrip("\r\n")
    if not cleaned:
        return None
    if len(cleaned) <= limit:
        return cleaned
    if limit <= 3:
        return cleaned[:limit]
    return cleaned[: limit - 3] + "..."


def extract_source_evidence(
    source: SourceFile | None,
    start_line: int | None,
    end_line: int | None,
) -> str | None:
    """Return the plain-text source span for a finding, truncated."""

    if source is None or start_line is None or start_line < 1:
        return None
    lines = source.content.splitlines()
    if start_line > len(lines):
        return None
    last = end_line if end_line is not None and end_line >= start_line else start_line
    last = min(last, len(lines))
    text = "\n".join(lines[start_line - 1 : last])
    return truncate_evidence(text)


def filename_for(finding: RawFinding) -> str:
    metadata = finding.metadata or {}
    for key in ("path", "filename"):
        value = metadata.get(key)
        if isinstance(value, str) and value:
            return value
    return ""


def finding_sort_key(finding: RawFinding) -> tuple[object, ...]:
    severity = (finding.severity or "").lower()
    start_line = finding.start_line
    return (
        SEVERITY_ORDER.get(severity, 5),
        start_line is None,
        start_line if start_line is not None else 0,
        filename_for(finding),
        finding.rule_id or "",
        finding.source or "",
        finding.start_col if finding.start_col is not None else 10**9,
        finding.end_line if finding.end_line is not None else 10**9,
        finding.end_col if finding.end_col is not None else 10**9,
        finding.message or "",
        finding.evidence or "",
    )


def order_findings(findings: Iterable[RawFinding]) -> list[RawFinding]:
    return sorted(findings, key=finding_sort_key)


def cap_findings(
    findings: Sequence[RawFinding], max_findings: int
) -> tuple[list[RawFinding], bool]:
    ordered = order_findings(findings)
    limit = max(0, int(max_findings))
    if len(ordered) <= limit:
        return ordered, False
    return ordered[:limit], True


__all__ = [
    "MAX_EVIDENCE_CHARS",
    "SEVERITY_ORDER",
    "cap_findings",
    "extract_source_evidence",
    "filename_for",
    "finding_sort_key",
    "map_bandit_confidence",
    "map_bandit_severity",
    "map_semgrep_confidence",
    "map_semgrep_severity",
    "normalise_cwe",
    "order_findings",
    "truncate_evidence",
]
