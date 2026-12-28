"""Analytics router (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary")
def get_analytics_summary() -> None:
    raise HTTPException(
        status_code=501,
        detail={"code": "NOT_IMPLEMENTED", "message": "Not implemented yet", "details": None},
    )


__all__ = ["router"]
