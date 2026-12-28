"""Meta router (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/model-card")
def get_model_card() -> None:
    raise HTTPException(
        status_code=501,
        detail={"code": "NOT_IMPLEMENTED", "message": "Not implemented yet", "details": None},
    )


__all__ = ["router"]
