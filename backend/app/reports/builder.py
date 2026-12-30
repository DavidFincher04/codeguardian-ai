"""Build the canonical ``ScanReport`` object from stored scan data (owner W7)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis.cag.constants import CAG_BUILDER_VERSION
from app.core.config import settings
from app.models import Scan, ScanFile
from app.reports.normalize import build_scan_summary, coerce_language
from app.schemas import (
    ModelCard,
    ReportLimits,
    ReportMethodology,
    ReportScan,
    ReportScope,
    ScanFileInfo,
    ScanReport,
    SourceKind,
)
from app.services.findings_service import all_findings
from app.services.functions_service import list_functions
from app.services.meta_service import load_model_card_bundle

REPORT_VERSION = "1.0"

# File extensions accepted by the intake pipeline (documented in the API
# contract). The report records them as part of the scan scope and limits.
ALLOWED_EXTENSIONS: tuple[str, ...] = (
    ".py",
    ".js",
    ".jsx",
    ".ts",
    ".tsx",
    ".c",
    ".h",
    ".cpp",
    ".cc",
    ".cxx",
    ".hpp",
)

REPORT_STATEMENT = (
    "SAST findings are line-level rule evidence produced by Bandit and Semgrep. "
    "CAG risk scores are function-level security-defect risk signals from the "
    "CAG GNN; they are not CWE classifications or proof of exploitability. "
    "Measured performance of the bundled CAG-GNN model on its held-out test "
    "split is near random (ROC-AUC 0.5311, 95% CI 0.4910-0.5678; accuracy "
    "0.5078; F1 0.4960) and its accuracy is below the majority-class baseline "
    "(0.5589), so risk bands are a demonstration signal rather than a working "
    "vulnerability detector. Functions that were skipped or failed scoring are "
    "shown as insufficient evidence and not scored."
)

STANDARD_LIMITATIONS: tuple[str, ...] = (
    "Only Python, JavaScript/TypeScript and C/C++ UTF-8 text files within the "
    "configured limits are analysed.",
    "CAG risk scores are statistical signals, not proof that a vulnerability is "
    "exploitable.",
    "Findings depend on the bundled Bandit and Semgrep rules, which can miss "
    "issues or produce false positives.",
)

FIXTURE_LIMITATION = (
    "This fixture model card contains deliberately fake placeholder numbers and "
    "must never be quoted as a measured result."
)


def _report_limitations(card: ModelCard | None, is_fixture: bool) -> list[str]:
    if card is None:
        return list(STANDARD_LIMITATIONS)
    if is_fixture:
        return [*STANDARD_LIMITATIONS, FIXTURE_LIMITATION]
    card_limitations = [line for line in card.limitations if line]
    if card_limitations:
        return card_limitations
    return list(STANDARD_LIMITATIONS)


def _scope_files(db: Session, scan: Scan) -> list[ScanFileInfo]:
    rows = db.execute(
        select(ScanFile).where(ScanFile.scan_id == scan.id)
    ).scalars().all()
    return [
        ScanFileInfo(
            id=str(row.id),
            filename=row.filename,
            language=coerce_language(row.language),
            size_bytes=row.size_bytes,
            sha256=(row.sha256 or "").strip(),
        )
        for row in rows
    ]


def build_report_model(db: Session, scan: Scan) -> ScanReport:
    """Assemble one ``ScanReport`` from persisted scan rows.

    The caller is responsible for checking that the scan is in a terminal
    status; ``report_service.build_report`` performs that check.
    """
    summary = build_scan_summary(scan.summary)
    card, is_fixture = load_model_card_bundle()

    return ScanReport(
        report_version=REPORT_VERSION,
        generated_at=datetime.now(timezone.utc),
        scan=ReportScan(
            id=str(scan.id),
            status=scan.status,
            created_at=scan.created_at,
            completed_at=scan.completed_at,
            engine_version=scan.engine_version,
            model_version=scan.model_version,
        ),
        scope=ReportScope(
            source_kind=SourceKind(scan.source_kind.value),
            files=_scope_files(db, scan),
            limits=ReportLimits(
                max_files=settings.max_files,
                max_total_bytes=settings.max_total_bytes,
                allowed_extensions=list(ALLOWED_EXTENSIONS),
            ),
        ),
        summary=summary,
        findings=all_findings(db, scan),
        functions=list_functions(db, scan).items,
        methodology=ReportMethodology(
            graph_mode=summary.graph_mode,
            builder_version=CAG_BUILDER_VERSION,
            model_version=scan.model_version,
            model_card=card,
            statement=REPORT_STATEMENT,
            limitations=_report_limitations(card, is_fixture),
        ),
    )


__all__ = [
    "ALLOWED_EXTENSIONS",
    "FIXTURE_LIMITATION",
    "REPORT_STATEMENT",
    "REPORT_VERSION",
    "STANDARD_LIMITATIONS",
    "build_report_model",
]
