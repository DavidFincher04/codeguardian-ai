"""Scans router (W0 placeholder; owner W3 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/scans", tags=["scans"])

_NOT_IMPLEMENTED = {
    "code": "NOT_IMPLEMENTED",
    "message": "Not implemented yet",
    "details": None,
}


def _not_implemented() -> HTTPException:
    return HTTPException(status_code=501, detail=dict(_NOT_IMPLEMENTED))


@router.post("", status_code=202)
def create_scan() -> None:
    raise _not_implemented()


@router.get("")
def list_scans() -> None:
    raise _not_implemented()


@router.get("/{scan_id}")
def get_scan(scan_id: str) -> None:
    del scan_id
    raise _not_implemented()


@router.delete("/{scan_id}", status_code=204)
def delete_scan(scan_id: str) -> None:
    del scan_id
    raise _not_implemented()


@router.get("/{scan_id}/files")
def list_scan_files(scan_id: str) -> None:
    del scan_id
    raise _not_implemented()


__all__ = ["router"]
