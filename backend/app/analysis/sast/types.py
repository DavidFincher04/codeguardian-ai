"""Frozen SAST interface dataclasses (docs/workstreams.md §2.5).

Owner after W0: W4 (``app/analysis/sast/**``). W3 codes against these names.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SourceFile:
    id: str
    filename: str
    language: str
    content: str


@dataclass(frozen=True)
class RawFinding:
    source: str
    rule_id: str
    title: str
    message: str
    explanation: str
    remediation: str
    cwe: str | None
    severity: str
    confidence: str | None
    start_line: int | None
    end_line: int | None
    start_col: int | None
    end_col: int | None
    evidence: str | None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AnalysisDiagnostic:
    code: str
    severity: str  # "info" | "warning" | "error"
    message: str
    file_id: str | None = None
    filename: str | None = None
    details: dict[str, Any] | None = None


@dataclass(frozen=True)
class ToolStatus:
    rerun: bool
    ok: bool
    version: str | None
    error: str | None


@dataclass
class SastOutcome:
    findings: list[RawFinding]
    diagnostics: list[AnalysisDiagnostic]
    tools: dict[str, ToolStatus]  # keys "bandit", "semgrep"
    findings_capped: bool = False


__all__ = [
    "AnalysisDiagnostic",
    "RawFinding",
    "SastOutcome",
    "SourceFile",
    "ToolStatus",
]
