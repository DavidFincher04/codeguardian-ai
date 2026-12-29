"""Scan persistence, serialization and lifecycle service (owner W3).

Contract: ``docs/workstreams.md`` A2.3 and the W3 section.

``create_scan`` validates nothing itself (the API layer calls
``validate_submission``); it persists a ``Scan`` plus its accepted
``ScanFile`` rows and the initial zero-filled summary in one transaction,
commits, then enqueues the scan id on the in-process worker queue.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import models
from app.core.config import settings
from app.models import Scan as ScanRow
from app.models import ScanFile as ScanFileRow
from app.models import User
from app.schemas import (
    Diagnostic,
    Language,
    ScanDetail,
    ScanFile,
    ScanFileInfo,
    ScanListItem,
)
from app.schemas import ScanStage as ScanStageSchema
from app.services.scan_validation import ValidatedSubmission
from app.services.summary_service import (
    build_initial_summary,
    normalize_diagnostics,
    normalize_summary,
)

logger = logging.getLogger("app.scan_service")

DEFAULT_LIMIT = 20
MAX_LIMIT = 100

_VALID_STAGES = {stage.value for stage in ScanStageSchema}


def _enum_value(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    raw = getattr(value, "value", None)
    return str(raw) if raw is not None else str(value)


def _normalize_stage(scan: ScanRow) -> str:
    stored = scan.stage
    if isinstance(stored, str) and stored in _VALID_STAGES:
        return stored
    status = _enum_value(scan.status)
    if status == "queued":
        return ScanStageSchema.queued.value
    if status == "running":
        return ScanStageSchema.detecting.value
    if status == "failed":
        return ScanStageSchema.failed.value
    return ScanStageSchema.done.value


def _normalize_progress(scan: ScanRow) -> int:
    try:
        value = int(scan.progress or 0)
    except (TypeError, ValueError):
        value = 0
    return max(0, min(100, value))


def create_scan(
    db: Session,
    user: User,
    submission: ValidatedSubmission,
    *,
    enqueue: bool = True,
) -> ScanRow:
    """Persist a validated submission and enqueue it for processing."""
    summary = build_initial_summary(
        files_scanned=len(submission.files),
        files_skipped=len(submission.skipped),
        diagnostics=submission.diagnostics,
    )
    scan = ScanRow(
        user_id=user.id,
        status=models.ScanStatus.queued,
        stage=ScanStageSchema.queued.value,
        progress=0,
        source_kind=models.SourceKind(submission.source_kind.value),
        engine_version=settings.engine_version,
        summary=summary,
    )
    db.add(scan)
    db.flush()

    for item in submission.files:
        db.add(
            ScanFileRow(
                scan_id=scan.id,
                filename=item.filename,
                language=item.language,
                size_bytes=item.size_bytes,
                content=item.content,
                sha256=item.sha256,
                diagnostics=[],
            )
        )

    db.commit()
    db.refresh(scan)

    if enqueue:
        try:
            from app.worker import worker as worker_module

            worker_module.enqueue_scan(str(scan.id))
        except Exception:  # pragma: no cover - queue put should not fail
            logger.exception("scan_enqueue_failed scan_id=%s", scan.id)
    return scan


def _list_conditions(
    user: User,
    *,
    status: Any = None,
    language: Any = None,
) -> list[Any]:
    clauses: list[Any] = [ScanRow.user_id == user.id]
    status_value = _enum_value(status)
    if status_value is not None:
        clauses.append(ScanRow.status == models.ScanStatus(status_value))
    language_value = _enum_value(language)
    if language_value is not None:
        clauses.append(
            ScanRow.files.any(ScanFileRow.language == language_value)
        )
    return clauses


def list_scans(
    db: Session,
    user: User,
    *,
    status: Any = None,
    language: Any = None,
    limit: int = DEFAULT_LIMIT,
    offset: int = 0,
) -> tuple[list[ScanRow], int]:
    """Return ``(scans, total)`` newest first for the current user."""
    conditions = _list_conditions(user, status=status, language=language)
    total = db.execute(
        select(func.count()).select_from(ScanRow).where(*conditions)
    ).scalar_one()
    rows = (
        db.execute(
            select(ScanRow)
            .where(*conditions)
            .order_by(ScanRow.created_at.desc(), ScanRow.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .scalars()
        .all()
    )
    return list(rows), int(total)


def delete_scan(db: Session, scan: ScanRow) -> None:
    """Delete a scan and cascade its files, findings and functions."""
    db.delete(scan)
    db.commit()


def list_scan_files(db: Session, scan: ScanRow) -> list[ScanFileRow]:
    """Return the scan's files ordered by filename."""
    rows = (
        db.execute(
            select(ScanFileRow)
            .where(ScanFileRow.scan_id == scan.id)
            .order_by(ScanFileRow.filename.asc(), ScanFileRow.id.asc())
        )
        .scalars()
        .all()
    )
    return list(rows)


def _list_fields(scan: ScanRow) -> dict[str, Any]:
    return {
        "id": str(scan.id),
        "status": _enum_value(scan.status),
        "stage": _normalize_stage(scan),
        "progress": _normalize_progress(scan),
        "source_kind": _enum_value(scan.source_kind),
        "created_at": scan.created_at,
        "started_at": scan.started_at,
        "completed_at": scan.completed_at,
        "error_message": scan.error_message,
        "summary": normalize_summary(scan.summary),
    }


def to_scan_list_item(scan: ScanRow) -> ScanListItem:
    """Serialize a scan row as a ``ScanListItem`` with a defensive summary."""
    return ScanListItem(**_list_fields(scan))


def to_scan_file_info(row: ScanFileRow) -> ScanFileInfo:
    return ScanFileInfo(
        id=str(row.id),
        filename=row.filename,
        language=Language(row.language),
        size_bytes=int(row.size_bytes),
        sha256=row.sha256,
    )


def to_scan_file(row: ScanFileRow) -> ScanFile:
    diagnostics = [
        Diagnostic.model_validate(item)
        for item in normalize_diagnostics(row.diagnostics)
    ]
    return ScanFile(
        id=str(row.id),
        filename=row.filename,
        language=Language(row.language),
        size_bytes=int(row.size_bytes),
        sha256=row.sha256,
        content=row.content,
        diagnostics=diagnostics,
    )


def to_scan_detail(db: Session, scan: ScanRow) -> ScanDetail:
    """Serialize a scan row as ``ScanDetail`` including file metadata."""
    files = list_scan_files(db, scan)
    return ScanDetail(
        **_list_fields(scan),
        engine_version=scan.engine_version or settings.engine_version,
        model_version=scan.model_version,
        files=[to_scan_file_info(row) for row in files],
    )


def serialize_scan_files(rows: Sequence[ScanFileRow]) -> list[ScanFile]:
    return [to_scan_file(row) for row in rows]


__all__ = [
    "DEFAULT_LIMIT",
    "MAX_LIMIT",
    "create_scan",
    "delete_scan",
    "list_scan_files",
    "list_scans",
    "serialize_scan_files",
    "to_scan_detail",
    "to_scan_file",
    "to_scan_file_info",
    "to_scan_list_item",
]
