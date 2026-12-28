"""Health router (W0 placeholder; owner W1 replaces it).

``GET /health`` returns ``200`` even when degraded. The placeholder reports every
check as not ok with ``detail="not implemented"``.
"""

from __future__ import annotations

from fastapi import APIRouter

from app.schemas.scans import (
    BanditCheck,
    DatabaseCheck,
    HealthChecks,
    HealthResponse,
    ModelCheck,
    SemgrepCheck,
    WorkerCheck,
)

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def get_health() -> HealthResponse:
    return HealthResponse(
        status="degraded",
        checks=HealthChecks(
            database=DatabaseCheck(ok=False, detail="not implemented"),
            worker=WorkerCheck(ok=False, queue_depth=0, active_scan_id=None),
            model=ModelCheck(ok=False, model_version=None, detail="not implemented"),
            semgrep=SemgrepCheck(ok=False, version=None, detail="not implemented"),
            bandit=BanditCheck(ok=False, version=None, detail="not implemented"),
        ),
    )


__all__ = ["router"]
