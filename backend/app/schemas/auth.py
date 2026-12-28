"""Auth schemas (frozen by W0; endpoints are implemented by W2)."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.common import UtcDatetime


class User(BaseModel):
    id: str
    email: str
    display_name: str | None
    created_at: UtcDatetime


class RegisterRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=8, max_length=128)
    display_name: str | None = None


class LoginRequest(BaseModel):
    """Login body is intentionally unconstrained (see DECISIONS.md D-14).

    Wrong or short passwords must reach the credential check and produce
    ``401 INVALID_CREDENTIALS`` rather than a ``422`` validation error.
    """

    email: str
    password: str


__all__ = ["User", "RegisterRequest", "LoginRequest"]
