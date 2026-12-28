"""Analytics router (owner W7)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.models import User
from app.schemas import AnalyticsSummary
from app.services.analytics_service import (
    get_analytics_summary as get_analytics_summary_service,
)

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/summary", response_model=AnalyticsSummary)
def get_analytics_summary(
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Session, Depends(get_db)],
) -> AnalyticsSummary:
    return get_analytics_summary_service(db, user)


__all__ = ["router"]
