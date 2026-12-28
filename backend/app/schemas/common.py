"""Shared enums, annotated scalars, pagination and error envelope (frozen by W0).

Mirrors the string-literal unions and helpers in ``frontend/src/lib/api/types.ts``.
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field, PlainSerializer

# ---------------------------------------------------------------------------
# Enums (§2.2) — identical values in SQLAlchemy models and TypeScript types.
# ---------------------------------------------------------------------------


class Severity(StrEnum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


class Confidence(StrEnum):
    high = "high"
    medium = "medium"
    low = "low"


class ScanStatus(StrEnum):
    queued = "queued"
    running = "running"
    completed = "completed"
    partial = "partial"
    failed = "failed"


class SourceKind(StrEnum):
    paste = "paste"
    files = "files"
    zip = "zip"


class ScanStage(StrEnum):
    queued = "queued"
    detecting = "detecting"
    sast = "sast"
    cag = "cag"
    scoring = "scoring"
    summarizing = "summarizing"
    done = "done"
    failed = "failed"


class FindingSource(StrEnum):
    bandit = "bandit"
    semgrep = "semgrep"


class FunctionStatus(StrEnum):
    scored = "scored"
    skipped = "skipped"
    failed = "failed"


class RiskBand(StrEnum):
    low = "low"
    medium = "medium"
    high = "high"


class GraphMode(StrEnum):
    full = "full"
    lite = "lite"


class NodeKind(StrEnum):
    entry = "entry"
    exit = "exit"
    declaration = "declaration"
    assignment = "assignment"
    call = "call"
    if_ = "if"
    loop = "loop"
    switch = "switch"
    return_ = "return"
    jump = "jump"
    block_other = "block-other"
    expression_other = "expression-other"


class EdgeType(StrEnum):
    ast = "ast"
    cfg = "cfg"
    control = "control"
    data = "data"
    dom = "dom"
    postdom = "postdom"


class Language(StrEnum):
    python = "python"
    javascript = "javascript"
    typescript = "typescript"
    c = "c"
    cpp = "cpp"


DiagnosticSeverity = Literal["info", "warning", "error"]

# ---------------------------------------------------------------------------
# Timestamps: ISO-8601 UTC with a trailing "Z" (§2.2).
# ---------------------------------------------------------------------------


def _serialize_utc(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return (
        value.astimezone(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z")
    )


UtcDatetime = Annotated[
    datetime,
    PlainSerializer(_serialize_utc, return_type=str, when_used="json"),
]

# ---------------------------------------------------------------------------
# Generic helpers and error envelope.
# ---------------------------------------------------------------------------

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """Paginated list response."""

    items: list[T]
    total: int
    limit: int
    offset: int


class CweCount(BaseModel):
    cwe: str
    count: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None


class ErrorResponse(BaseModel):
    """Standard non-2xx error envelope (§2.2)."""

    error: ErrorDetail


class NotImplementedErrorBody(BaseModel):
    """Error body used only by W0 placeholder routers (HTTP 501)."""

    error: ErrorDetail = Field(
        default_factory=lambda: ErrorDetail(
            code="NOT_IMPLEMENTED",
            message="Not implemented yet",
            details=None,
        )
    )


__all__ = [
    "Severity",
    "Confidence",
    "ScanStatus",
    "SourceKind",
    "ScanStage",
    "FindingSource",
    "FunctionStatus",
    "RiskBand",
    "GraphMode",
    "NodeKind",
    "EdgeType",
    "Language",
    "DiagnosticSeverity",
    "UtcDatetime",
    "Page",
    "CweCount",
    "ErrorDetail",
    "ErrorResponse",
]
