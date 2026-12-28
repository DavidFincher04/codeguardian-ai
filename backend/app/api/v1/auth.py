"""Auth router (W0 placeholder; owner W2 replaces it)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

router = APIRouter(prefix="/auth", tags=["auth"])

# Placeholder-only code (not part of the stable §2.2 production code list).
_NOT_IMPLEMENTED = {
    "code": "NOT_IMPLEMENTED",
    "message": "Not implemented yet",
    "details": None,
}


def _not_implemented() -> HTTPException:
    return HTTPException(status_code=501, detail=dict(_NOT_IMPLEMENTED))


@router.post("/register", status_code=201)
def register() -> None:
    raise _not_implemented()


@router.post("/login")
def login() -> None:
    raise _not_implemented()


@router.post("/logout", status_code=204)
def logout() -> None:
    raise _not_implemented()


@router.get("/me")
def me() -> None:
    raise _not_implemented()


__all__ = ["router"]
