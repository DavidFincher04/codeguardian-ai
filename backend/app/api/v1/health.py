"""Health router (owner W1).

``GET /api/v1/health`` requires no authentication and always returns ``200``
even when degraded. Contract: ``docs/workstreams.md`` §2.3 and
``docs/contracts/api.md``.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.scans import HealthResponse
from app.services import health_service

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    """Return the truthful health of database, worker, model, semgrep and bandit."""
    return health_service.get_health()


__all__ = ["router"]
