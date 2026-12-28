"""Results, CAG graph, analytics, model card and report schemas (frozen by W0)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.schemas.common import (
    Confidence,
    CweCount,
    EdgeType,
    FindingSource,
    FunctionStatus,
    GraphMode,
    Language,
    NodeKind,
    RiskBand,
    ScanStage,
    ScanStatus,
    Severity,
    SourceKind,
    UtcDatetime,
)
from app.schemas.scans import Diagnostic, ScanFileInfo, ScanListItem, ScanSummary


class Finding(BaseModel):
    id: str
    scan_id: str
    file_id: str
    filename: str
    language: Language
    source: FindingSource
    rule_id: str
    title: str
    message: str
    explanation: str
    remediation: str
    cwe: str | None
    severity: Severity
    confidence: Confidence | None
    start_line: int | None
    end_line: int | None
    start_col: int | None
    end_col: int | None
    evidence: str | None
    metadata: dict[str, Any] = Field(default_factory=dict)


class TopNode(BaseModel):
    node_id: str
    attention: float
    kind: NodeKind
    text: str
    start_line: int | None
    end_line: int | None


class FunctionSummary(BaseModel):
    id: str
    scan_id: str
    file_id: str
    filename: str
    function_name: str
    start_line: int
    end_line: int
    status: FunctionStatus
    risk_probability: float | None
    risk_band: RiskBand | None
    top_nodes: list[TopNode]
    diagnostics: list[Diagnostic]
    model_version: str | None


class FunctionList(BaseModel):
    items: list[FunctionSummary]
    total: int


class CagNode(BaseModel):
    id: str
    kind: NodeKind
    text: str
    tokens: list[str]
    start_line: int | None
    end_line: int | None
    start_col: int | None
    end_col: int | None
    is_synthetic: bool
    attention: float | None = None


class CagEdge(BaseModel):
    source: str
    target: str
    type: EdgeType
    label: str | None = None


class GraphStats(BaseModel):
    node_count: int
    total_edges: int
    edge_counts: dict[EdgeType, int]

    @field_validator("edge_counts")
    @classmethod
    def _require_all_edge_types(cls, value: dict[EdgeType, int]) -> dict[EdgeType, int]:
        missing = [key.value for key in EdgeType if key not in value]
        if missing:
            raise ValueError(
                "edge_counts must contain all six edge types; missing: "
                + ", ".join(missing)
            )
        return value


class CagWarning(BaseModel):
    code: str
    message: str


class CagGraph(BaseModel):
    schema_version: Literal["cag-json-1"]
    mode: GraphMode
    builder_version: str
    nodes: list[CagNode]
    edges: list[CagEdge]
    stats: GraphStats
    warnings: list[CagWarning]


class FunctionGraph(BaseModel):
    function: FunctionSummary
    graph: CagGraph | None


class AnalyticsSummary(BaseModel):
    scans_total: int
    scans_completed: int
    scans_partial: int
    scans_failed: int
    scans_in_progress: int
    findings_total: int
    findings_by_severity: dict[Severity, int]
    findings_by_language: dict[Language, int] = Field(default_factory=dict)
    top_cwes: list[CweCount]
    functions_scored: int
    functions_high_risk: int
    recent_scans: list[ScanListItem]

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


# ---------------------------------------------------------------------------
# Model card (§2.5) and GET /meta/model-card
# ---------------------------------------------------------------------------


class DatasetCounts(BaseModel):
    raw: int
    deduped: int
    eligible: int
    skipped: int
    train: int
    validation: int
    test: int


class ModelCardDataset(BaseModel):
    name: str
    source: str
    license: str
    label_definition: str
    caveat: str
    counts: DatasetCounts


class ModelCardGraph(BaseModel):
    mode: GraphMode
    builder_version: str
    node_kinds: list[NodeKind]
    edge_types: list[EdgeType]
    caveat: str


class ModelCardTraining(BaseModel):
    seed: int
    epochs: int
    batch_size: int
    learning_rate: float
    parameters: int
    hardware: str
    selected_threshold: float


class ConfusionMatrix(BaseModel):
    tn: int
    fp: int
    fn: int
    tp: int


class EvaluationMetrics(BaseModel):
    accuracy: float
    precision: float
    recall: float
    f1: float
    roc_auc: float
    pr_auc: float
    brier: float
    confusion_matrix: ConfusionMatrix


class BaselineMajority(BaseModel):
    accuracy: float
    f1: float


class AblationAstOnly(BaseModel):
    accuracy: float
    f1: float
    roc_auc: float


class ModelCardEvaluation(BaseModel):
    split: Literal["test"]
    metrics: EvaluationMetrics
    baseline_majority: BaselineMajority
    ablation_ast_only: AblationAstOnly | None


class ModelCardCitation(BaseModel):
    paper: str
    doi: str


class ModelCard(BaseModel):
    schema_version: Literal["model-card-1"]
    model_version: str
    title: str
    summary: str
    intended_use: str
    out_of_scope_use: str
    dataset: ModelCardDataset
    graph: ModelCardGraph
    training: ModelCardTraining
    evaluation: ModelCardEvaluation
    limitations: list[str]
    citation: ModelCardCitation


class RulesSummary(BaseModel):
    bandit_enabled: bool
    semgrep_rule_count: int


class ModelCardResponse(BaseModel):
    available: bool
    model_version: str | None
    model_card: ModelCard | None
    graph_mode: GraphMode | None
    rules_summary: RulesSummary


# ---------------------------------------------------------------------------
# JSON report (GET /scans/{id}/report?format=json, owner W7)
# ---------------------------------------------------------------------------


class ReportScan(BaseModel):
    id: str
    status: ScanStatus
    created_at: UtcDatetime
    completed_at: UtcDatetime | None
    engine_version: str
    model_version: str | None


class ReportLimits(BaseModel):
    max_files: int
    max_total_bytes: int
    allowed_extensions: list[str]


class ReportScope(BaseModel):
    source_kind: SourceKind
    files: list[ScanFileInfo]
    limits: ReportLimits


class ReportMethodology(BaseModel):
    graph_mode: GraphMode
    builder_version: str
    model_version: str | None
    model_card: ModelCard | None
    statement: str
    limitations: list[str]


class ScanReport(BaseModel):
    report_version: Literal["1.0"]
    generated_at: UtcDatetime
    scan: ReportScan
    scope: ReportScope
    summary: ScanSummary
    findings: list[Finding]
    functions: list[FunctionSummary]
    methodology: ReportMethodology


__all__ = [
    "Finding",
    "TopNode",
    "FunctionSummary",
    "FunctionList",
    "CagNode",
    "CagEdge",
    "GraphStats",
    "CagWarning",
    "CagGraph",
    "FunctionGraph",
    "AnalyticsSummary",
    "DatasetCounts",
    "ModelCardDataset",
    "ModelCardGraph",
    "ModelCardTraining",
    "ConfusionMatrix",
    "EvaluationMetrics",
    "BaselineMajority",
    "AblationAstOnly",
    "ModelCardEvaluation",
    "ModelCardCitation",
    "ModelCard",
    "RulesSummary",
    "ModelCardResponse",
    "ReportScan",
    "ReportLimits",
    "ReportScope",
    "ReportMethodology",
    "ScanReport",
]
