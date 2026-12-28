"""Report router (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/scans", tags=["reports"])


@router.get("/{scan_id}/report")
def get_report(scan_id: str) -> None:
    del scan_id
    raise HTTPException(
        status_code=501,
        detail={"code": "NOT_IMPLEMENTED", "message": "Not implemented yet", "details": None},
    )


__all__ = ["router"]
