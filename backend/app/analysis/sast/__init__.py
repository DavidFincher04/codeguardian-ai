"""SAST facade: run Bandit (Python) and Semgrep OSS (JS/TS/C/C++).

Contract: docs/workstreams.md §2.5. ``run_sast`` never raises for missing
binaries, crashes, timeouts, invalid tool output or foreign tool paths.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from app.analysis.sast.bandit_adapter import run_bandit
from app.analysis.sast.config import load_settings
from app.analysis.sast.explanations import load_explanations
from app.analysis.sast.normalize import cap_findings
from app.analysis.sast.semgrep_adapter import run_semgrep
from app.analysis.sast.staging import stage_files
from app.analysis.sast.types import (
    AnalysisDiagnostic,
    RawFinding,
    SastOutcome,
    SourceFile,
    ToolStatus,
)

TOOLS: tuple[str, ...] = ("bandit", "semgrep")
_SEMGREP_LANGUAGES = {"javascript", "typescript", "c", "cpp"}


def run_sast(files: Sequence[SourceFile], workdir: Path) -> SastOutcome:
    """Scan submitted source files and return normalized, ordered findings."""

    settings = load_settings()
    workdir_path = Path(workdir)
    workdir_path.mkdir(parents=True, exist_ok=True)

    staged, by_path, diagnostics = stage_files(list(files), workdir_path)
    python_files = [item for item in staged if item.language == "python"]
    semgrep_files = [
        item for item in staged if item.language in _SEMGREP_LANGUAGES
    ]

    findings: list[RawFinding] = []
    tools: dict[str, ToolStatus] = {}

    if not python_files and not semgrep_files:
        return SastOutcome(
            findings=[],
            diagnostics=diagnostics,
            tools={},
            findings_capped=False,
        )

    explanations = load_explanations(settings.explanations_dir)

    if python_files:
        bandit_findings, bandit_diagnostics, bandit_status = run_bandit(
            python_files,
            by_path,
            workdir=workdir_path,
            settings=settings,
            explanations=explanations,
        )
        findings.extend(bandit_findings)
        diagnostics.extend(bandit_diagnostics)
        tools["bandit"] = bandit_status

    if semgrep_files:
        semgrep_findings, semgrep_diagnostics, semgrep_status = run_semgrep(
            semgrep_files,
            by_path,
            workdir=workdir_path,
            settings=settings,
            explanations=explanations,
        )
        findings.extend(semgrep_findings)
        diagnostics.extend(semgrep_diagnostics)
        tools["semgrep"] = semgrep_status

    ordered, capped = cap_findings(findings, settings.max_findings)
    if capped:
        diagnostics.append(
            AnalysisDiagnostic(
                code="FINDINGS_CAPPED",
                severity="warning",
                message=f"Findings were capped at {settings.max_findings}.",
                details={
                    "max_findings": settings.max_findings,
                    "total_findings": len(findings),
                },
            )
        )

    return SastOutcome(
        findings=ordered,
        diagnostics=diagnostics,
        tools=tools,
        findings_capped=capped,
    )


__all__ = [
    "AnalysisDiagnostic",
    "RawFinding",
    "SastOutcome",
    "SourceFile",
    "ToolStatus",
    "run_sast",
]
