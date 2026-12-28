"""Functions and graph router (W0 placeholder; owner W7 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/scans", tags=["results"])

_NOT_IMPLEMENTED = {
    "code": "NOT_IMPLEMENTED",
    "message": "Not implemented yet",
    "details": None,
}


def _not_implemented() -> HTTPException:
    return HTTPException(status_code=501, detail=dict(_NOT_IMPLEMENTED))


@router.get("/{scan_id}/functions")
def list_functions(scan_id: str) -> None:
    del scan_id
    raise _not_implemented()


@router.get("/{scan_id}/functions/{function_id}/graph")
def get_function_graph(scan_id: str, function_id: str) -> None:
    del scan_id, function_id
    raise _not_implemented()


__all__ = ["router"]
