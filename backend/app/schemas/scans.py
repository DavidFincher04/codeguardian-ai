"""Scan, diagnostic and health schemas (frozen by W0)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import (
    CweCount,
    DiagnosticSeverity,
    FindingSource,
    GraphMode,
    Language,
    RiskBand,
    ScanStage,
    ScanStatus,
    Severity,
    SourceKind,
    UtcDatetime,
)


class Diagnostic(BaseModel):
    code: str
    severity: DiagnosticSeverity
    stage: ScanStage
    message: str
    file_id: str | None = None
    filename: str | None = None
    function_name: str | None = None
    details: dict[str, Any] | None = None


class ScanSummary(BaseModel):
    files_total: int
    files_scanned: int
    files_skipped: int
    findings_total: int
    findings_by_severity: dict[Severity, int]
    findings_by_source: dict[FindingSource, int]
    findings_by_language: dict[Language, int] = Field(default_factory=dict)
    top_cwes: list[CweCount]
    functions_total: int
    functions_scored: int
    functions_skipped: int
    functions_failed: int
    functions_by_band: dict[RiskBand, int]
    findings_capped: bool
    graph_mode: GraphMode
    diagnostics: list[Diagnostic]

    @field_validator("findings_by_severity")
    @classmethod
    def _require_all_severities(cls, value: dict[Severity, int]) -> dict[Severity, int]:
        missing = [key.value for key in Severity if key not in value]
        if missing:
            raise ValueError(
                "findings_by_severity must contain all five keys; missing: "
                + ", ".join(missing)
            )
        return value

    @field_validator("findings_by_source")
    @classmethod
    def _require_all_sources(
        cls, value: dict[FindingSource, int]
    ) -> dict[FindingSource, int]:
        missing = [key.value for key in FindingSource if key not in value]
        if missing:
            raise ValueError(
                "findings_by_source must contain both keys; missing: "
                + ", ".join(missing)
            )
        return value

    @field_validator("functions_by_band")
    @classmethod
    def _require_all_bands(cls, value: dict[RiskBand, int]) -> dict[RiskBand, int]:
        missing = [key.value for key in RiskBand if key not in value]
        if missing:
            raise ValueError(
                "functions_by_band must contain all three keys; missing: "
                + ", ".join(missing)
            )
        return value


class ScanListItem(BaseModel):
    id: str
    status: ScanStatus
    stage: ScanStage
    progress: int = Field(ge=0, le=100)
    source_kind: SourceKind
    created_at: UtcDatetime
    started_at: UtcDatetime | None
    completed_at: UtcDatetime | None
    error_message: str | None
    summary: ScanSummary


class ScanFileInfo(BaseModel):
    id: str
    filename: str
    language: Language
    size_bytes: int
    sha256: str


class ScanDetail(ScanListItem):
    engine_version: str
    model_version: str | None
    files: list[ScanFileInfo]


class ScanFile(ScanFileInfo):
    content: str
    diagnostics: list[Diagnostic]


class ScanAccepted(BaseModel):
    id: str
    status: Literal["queued"]
    created_at: UtcDatetime


class ScanFileList(BaseModel):
    items: list[ScanFile]


# ---------------------------------------------------------------------------
# Health (GET /health, owner W1)
# ---------------------------------------------------------------------------


class DatabaseCheck(BaseModel):
    ok: bool
    detail: str | None = None


class WorkerCheck(BaseModel):
    ok: bool
    queue_depth: int
    active_scan_id: str | None


class ModelCheck(BaseModel):
    ok: bool
    model_version: str | None
    detail: str | None = None


class SemgrepCheck(BaseModel):
    ok: bool
    version: str | None
    detail: str | None = None


class BanditCheck(BaseModel):
    ok: bool
    version: str | None
    detail: str | None = None


class HealthChecks(BaseModel):
    database: DatabaseCheck
    worker: WorkerCheck
    model: ModelCheck
    semgrep: SemgrepCheck
    bandit: BanditCheck


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    checks: HealthChecks


__all__ = [
    "Diagnostic",
    "ScanSummary",
    "ScanListItem",
    "ScanFileInfo",
    "ScanDetail",
    "ScanFile",
    "ScanAccepted",
    "ScanFileList",
    "DatabaseCheck",
    "WorkerCheck",
    "ModelCheck",
    "SemgrepCheck",
    "BanditCheck",
    "HealthChecks",
    "HealthResponse",
]
