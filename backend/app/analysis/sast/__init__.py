"""SAST facade (W0 placeholder; owner W4 replaces the internals).

Contract: docs/workstreams.md §2.5. ``run_sast`` must never raise for tool
failures. The placeholder reports both tools as missing and returns no findings.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from app.analysis.sast.types import (
    AnalysisDiagnostic,
    RawFinding,
    SastOutcome,
    SourceFile,
    ToolStatus,
)

TOOLS: tuple[str, ...] = ("bandit", "semgrep")


def run_sast(files: Sequence[SourceFile], workdir: Path) -> SastOutcome:
    """Placeholder: return no findings and a TOOL_MISSING diagnostic per tool."""
    del files, workdir  # the placeholder ignores its inputs
    diagnostics = [
        AnalysisDiagnostic(
            code="TOOL_MISSING",
            severity="error",
            message=f"{tool} is not available: SAST engine is not implemented yet",
            details={"tool": tool},
        )
        for tool in TOOLS
    ]
    tools = {
        tool: ToolStatus(
            rerun=False,
            ok=False,
            version=None,
            error="not implemented",
        )
        for tool in TOOLS
    }
    return SastOutcome(
        findings=[],
        diagnostics=diagnostics,
        tools=tools,
        findings_capped=False,
    )


__all__ = [
    "AnalysisDiagnostic",
    "RawFinding",
    "SastOutcome",
    "SourceFile",
    "ToolStatus",
    "run_sast",
]
