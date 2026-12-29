"""Findings router (owner W7)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_owned_scan
from app.models import Scan
from app.schemas import Finding, FindingSource, Language, Page, Severity
from app.services.findings_service import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    list_findings as list_findings_service,
)

router = APIRouter(prefix="/scans", tags=["results"])


@router.get("/{scan_id}/findings", response_model=Page[Finding])
def list_findings(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
    severity: Annotated[Severity | None, Query()] = None,
    source: Annotated[FindingSource | None, Query()] = None,
    language: Annotated[Language | None, Query()] = None,
    cwe: Annotated[str | None, Query()] = None,
    file_id: Annotated[str | None, Query()] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[Finding]:
    return list_findings_service(
        db,
        scan,
        severity=severity,
        source=source,
        language=language,
        cwe=cwe,
        file_id=file_id,
        limit=limit,
        offset=offset,
    )


__all__ = ["router"]
