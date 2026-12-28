"""Meta router (owner W7)."""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas import ModelCardResponse
from app.services.meta_service import get_model_card_response

router = APIRouter(prefix="/meta", tags=["meta"])


@router.get("/model-card", response_model=ModelCardResponse)
def get_model_card() -> ModelCardResponse:
    return get_model_card_response()


__all__ = ["router"]
