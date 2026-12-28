"""Per-user analytics summary service (owner W7)."""

from __future__ import annotations

from typing import Any

from sqlalchemy import Select, desc, func, select
from sqlalchemy.orm import Session

from app.models import (
    Finding as FindingRow,
    FunctionAnalysis,
    RiskBand as RiskBandModel,
    Scan,
    ScanFile,
    ScanStatus as ScanStatusModel,
    Severity as SeverityModel,
    User,
)
from app.reports.normalize import build_scan_summary, coerce_language
from app.schemas import (
    AnalyticsSummary,
    CweCount,
    FindingSource,
    FunctionStatus,
    Language,
    RiskBand,
    ScanListItem,
    ScanStage,
    ScanStatus,
    ScanSummary,
    Severity,
    SourceKind,
)

TOP_CWE_LIMIT = 10
RECENT_SCAN_LIMIT = 5

_SEVERITY_TO_MODEL = {
    severity: SeverityModel(severity.value) for severity in Severity
}
_FUNCTION_STATUS_SCORED = "scored"
_RISK_BAND_HIGH = RiskBandModel.high


def _scan_stage(scan: Scan) -> ScanStage:
    """Return a valid stage, synthesising one when the stored value is absent."""
    if scan.stage:
        try:
            return ScanStage(scan.stage)
        except ValueError:
            pass
    status = ScanStatus(scan.status.value)
    if status == ScanStatus.failed:
        return ScanStage.failed
    if status == ScanStatus.queued:
        return ScanStage.queued
    if status == ScanStatus.running:
        return ScanStage.sast
    return ScanStage.done


def _scan_progress(scan: Scan) -> int:
    try:
        value = int(scan.progress)
    except (TypeError, ValueError):
        return 0
    return max(0, min(100, value))


def _scan_list_item(scan: Scan, summary: ScanSummary) -> ScanListItem:
    return ScanListItem(
        id=str(scan.id),
        status=ScanStatus(scan.status.value),
        stage=_scan_stage(scan),
        progress=_scan_progress(scan),
        source_kind=SourceKind(scan.source_kind.value),
        created_at=scan.created_at,
        started_at=scan.started_at,
        completed_at=scan.completed_at,
        error_message=scan.error_message,
        summary=summary,
    )


def _scan_counts(db: Session, user: User) -> dict[ScanStatus, int]:
    rows = db.execute(
        select(Scan.status, func.count())
        .where(Scan.user_id == user.id)
        .group_by(Scan.status)
    ).all()
    counts = {status: 0 for status in ScanStatus}
    for status, count in rows:
        counts[ScanStatus(status.value)] = int(count)
    return counts


def _findings_total(db: Session, user: User) -> int:
    return int(
        db.execute(
            select(func.count())
            .select_from(FindingRow)
            .join(Scan, FindingRow.scan_id == Scan.id)
            .where(Scan.user_id == user.id)
        ).scalar_one()
    )


def _findings_by_severity(db: Session, user: User) -> dict[Severity, int]:
    rows = db.execute(
        select(FindingRow.severity, func.count())
        .join(Scan, FindingRow.scan_id == Scan.id)
        .where(Scan.user_id == user.id)
        .group_by(FindingRow.severity)
    ).all()
    counts = {severity: 0 for severity in Severity}
    for severity, count in rows:
        counts[Severity(severity.value)] = int(count)
    return counts


def _findings_by_language(db: Session, user: User) -> dict[Language, int]:
    rows = db.execute(
        select(ScanFile.language, func.count())
        .select_from(FindingRow)
        .join(Scan, FindingRow.scan_id == Scan.id)
        .join(ScanFile, FindingRow.file_id == ScanFile.id)
        .where(Scan.user_id == user.id)
        .group_by(ScanFile.language)
    ).all()
    raw_counts: dict[str, int] = {}
    for language_text, count in rows:
        language = coerce_language(language_text)
        raw_counts[language.value] = raw_counts.get(language.value, 0) + int(count)
    counts: dict[Language, int] = {}
    for language in Language:
        value = raw_counts.get(language.value, 0)
        if value:
            counts[language] = value
    return counts


def _top_cwes(db: Session, user: User) -> list[CweCount]:
    count_expr = func.count().label("cwe_count")
    rows = db.execute(
        select(FindingRow.cwe, count_expr)
        .join(Scan, FindingRow.scan_id == Scan.id)
        .where(
            Scan.user_id == user.id,
            FindingRow.cwe.is_not(None),
            FindingRow.cwe != "",
        )
        .group_by(FindingRow.cwe)
        .order_by(desc(count_expr), FindingRow.cwe.asc())
        .limit(TOP_CWE_LIMIT)
    ).all()
    return [CweCount(cwe=str(cwe), count=int(count)) for cwe, count in rows]


def _function_counts(db: Session, user: User) -> tuple[int, int]:
    base: Select[Any] = (
        select(func.count())
        .select_from(FunctionAnalysis)
        .join(Scan, FunctionAnalysis.scan_id == Scan.id)
        .where(Scan.user_id == user.id)
    )
    scored = int(
        db.execute(
            base.where(FunctionAnalysis.status == _FUNCTION_STATUS_SCORED)
        ).scalar_one()
    )
    high_risk = int(
        db.execute(
            base.where(FunctionAnalysis.risk_band == _RISK_BAND_HIGH)
        ).scalar_one()
    )
    return scored, high_risk


def _recent_scans(db: Session, user: User) -> list[ScanListItem]:
    scans = db.execute(
        select(Scan)
        .where(Scan.user_id == user.id)
        .order_by(Scan.created_at.desc(), Scan.id.desc())
        .limit(RECENT_SCAN_LIMIT)
    ).scalars().all()
    return [
        _scan_list_item(scan, build_scan_summary(scan.summary))
        for scan in scans
    ]


def get_analytics_summary(db: Session, user: User) -> AnalyticsSummary:
    """Aggregate all of ``user``'s scans and findings into one summary."""
    scan_counts = _scan_counts(db, user)
    scans_total = sum(scan_counts.values())
    by_severity = _findings_by_severity(db, user)
    scored, high_risk = _function_counts(db, user)

    return AnalyticsSummary(
        scans_total=scans_total,
        scans_completed=scan_counts[ScanStatus.completed],
        scans_partial=scan_counts[ScanStatus.partial],
        scans_failed=scan_counts[ScanStatus.failed],
        scans_in_progress=(
            scan_counts[ScanStatus.queued] + scan_counts[ScanStatus.running]
        ),
        findings_total=_findings_total(db, user),
        findings_by_severity=by_severity,
        findings_by_language=_findings_by_language(db, user),
        top_cwes=_top_cwes(db, user),
        functions_scored=scored,
        functions_high_risk=high_risk,
        recent_scans=_recent_scans(db, user),
    )


__all__ = [
    "RECENT_SCAN_LIMIT",
    "TOP_CWE_LIMIT",
    "get_analytics_summary",
]
