"""Findings router (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/scans", tags=["results"])


@router.get("/{scan_id}/findings")
def list_findings(scan_id: str) -> None:
    del scan_id
    raise HTTPException(
        status_code=501,
        detail={"code": "NOT_IMPLEMENTED", "message": "Not implemented yet", "details": None},
    )


__all__ = ["router"]
