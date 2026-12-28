"""Report router (owner W7)."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.api.deps import get_db, get_owned_scan
from app.models import Scan
from app.services.report_service import (
    build_report,
    render_report_html,
    render_report_json,
)

router = APIRouter(prefix="/scans", tags=["reports"])


@router.get("/{scan_id}/report")
def get_report(
    scan: Annotated[Scan, Depends(get_owned_scan)],
    db: Annotated[Session, Depends(get_db)],
    report_format: Annotated[
        Literal["json", "html"], Query(alias="format")
    ] = "json",
) -> Response:
    report = build_report(db, scan)
    if report_format == "html":
        return Response(
            content=render_report_html(report),
            media_type="text/html; charset=utf-8",
            headers={"Content-Disposition": "inline"},
        )
    return Response(
        content=render_report_json(report),
        media_type="application/json",
        headers={
            "Content-Disposition": (
                f'attachment; filename="codeguardian-scan-{scan.id}.json"'
            )
        },
    )


__all__ = ["router"]
