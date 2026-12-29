"""Findings listing service (owner W7)."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import (
    Finding as FindingRow,
    FindingSource as FindingSourceModel,
    Scan,
    ScanFile,
    Severity as SeverityModel,
)
from app.reports.normalize import coerce_language
from app.schemas import (
    Finding,
    FindingSource,
    Language,
    Page,
    Severity,
)

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

_SEVERITY_RANK = case(
    (FindingRow.severity == SeverityModel.critical, 0),
    (FindingRow.severity == SeverityModel.high, 1),
    (FindingRow.severity == SeverityModel.medium, 2),
    (FindingRow.severity == SeverityModel.low, 3),
    (FindingRow.severity == SeverityModel.info, 4),
    else_=99,
)

_ORDER_BY = (
    _SEVERITY_RANK.asc(),
    FindingRow.start_line.asc().nulls_last(),
    ScanFile.filename.asc(),
    FindingRow.id.asc(),
)


def _to_finding(row: FindingRow, scan_file: ScanFile) -> Finding:
    return Finding(
        id=str(row.id),
        scan_id=str(row.scan_id),
        file_id=str(row.file_id),
        filename=scan_file.filename,
        language=coerce_language(scan_file.language),
        source=FindingSource(row.source.value),
        rule_id=row.rule_id,
        title=row.title,
        message=row.message,
        explanation=row.explanation,
        remediation=row.remediation,
        cwe=row.cwe,
        severity=Severity(row.severity.value),
        confidence=(
            row.confidence.value if row.confidence is not None else None
        ),
        start_line=row.start_line,
        end_line=row.end_line,
        start_col=row.start_col,
        end_col=row.end_col,
        evidence=row.evidence,
        metadata=dict(row.metadata_ or {}),
    )


def _conditions(
    scan: Scan,
    *,
    severity: Severity | None = None,
    source: FindingSource | None = None,
    language: Language | None = None,
    cwe: str | None = None,
    file_id: uuid.UUID | None = None,
) -> list[Any]:
    clauses: list[Any] = [FindingRow.scan_id == scan.id]
    if severity is not None:
        clauses.append(FindingRow.severity == SeverityModel(severity.value))
    if source is not None:
        clauses.append(FindingRow.source == FindingSourceModel(source.value))
    if language is not None:
        clauses.append(ScanFile.language == language.value)
    if cwe is not None:
        clauses.append(FindingRow.cwe == cwe)
    if file_id is not None:
        clauses.append(FindingRow.file_id == file_id)
    return clauses


def _parse_file_id(file_id: str | None) -> tuple[bool, uuid.UUID | None]:
    if file_id is None:
        return True, None
    try:
        return True, uuid.UUID(str(file_id))
    except (ValueError, AttributeError, TypeError):
        return False, None


def list_findings(
    db: Session,
    scan: Scan,
    *,
    severity: Severity | None = None,
    source: FindingSource | None = None,
    language: Language | None = None,
    cwe: str | None = None,
    file_id: str | None = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> Page[Finding]:
    """Return a filtered, ordered and paginated page of findings for ``scan``."""
    valid_file_id, parsed_file_id = _parse_file_id(file_id)
    if not valid_file_id:
        return Page[Finding](items=[], total=0, limit=limit, offset=offset)

    clauses = _conditions(
        scan,
        severity=severity,
        source=source,
        language=language,
        cwe=cwe,
        file_id=parsed_file_id,
    )

    total = db.execute(
        select(func.count())
        .select_from(FindingRow)
        .join(ScanFile, FindingRow.file_id == ScanFile.id)
        .where(*clauses)
    ).scalar_one()

    rows = db.execute(
        select(FindingRow, ScanFile)
        .join(ScanFile, FindingRow.file_id == ScanFile.id)
        .where(*clauses)
        .order_by(*_ORDER_BY)
        .limit(limit)
        .offset(offset)
    ).all()

    return Page[Finding](
        items=[_to_finding(row, scan_file) for row, scan_file in rows],
        total=int(total),
        limit=limit,
        offset=offset,
    )


def all_findings(db: Session, scan: Scan) -> list[Finding]:
    """Return every finding for ``scan`` in canonical order (for reports)."""
    rows = db.execute(
        select(FindingRow, ScanFile)
        .join(ScanFile, FindingRow.file_id == ScanFile.id)
        .where(FindingRow.scan_id == scan.id)
        .order_by(*_ORDER_BY)
    ).all()
    return [_to_finding(row, scan_file) for row, scan_file in rows]


__all__ = ["DEFAULT_LIMIT", "MAX_LIMIT", "all_findings", "list_findings"]
