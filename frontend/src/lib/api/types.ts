/**
 * CodeGuardian AI API types (frozen by W0).
 *
 * Mirror of the Pydantic schemas in `backend/app/schemas/` and of
 * `docs/workstreams.md` §2.3 / §2.5. Field names are snake_case in JSON and
 * TypeScript. Every enum is a string-literal union with identical values in
 * SQLAlchemy, Pydantic and TypeScript. Do not edit without W12 approval.
 */

// ---------------------------------------------------------------------------
// Enums (§2.2)
// ---------------------------------------------------------------------------

export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type Confidence = "high" | "medium" | "low";
export type ScanStatus = "queued" | "running" | "completed" | "partial" | "failed";
export type SourceKind = "paste" | "files" | "zip";
export type ScanStage =
  | "queued"
  | "detecting"
  | "sast"
  | "cag"
  | "scoring"
  | "summarizing"
  | "done"
  | "failed";
export type FindingSource = "bandit" | "semgrep";
export type FunctionStatus = "scored" | "skipped" | "failed";
export type RiskBand = "low" | "medium" | "high";
export type GraphMode = "full" | "lite";
export type NodeKind =
  | "entry"
  | "exit"
  | "declaration"
  | "assignment"
  | "call"
  | "if"
  | "loop"
  | "switch"
  | "return"
  | "jump"
  | "block-other"
  | "expression-other";
export type EdgeType = "ast" | "cfg" | "control" | "data" | "dom" | "postdom";
export type Language = "python" | "javascript" | "typescript" | "c" | "cpp";
export type DiagnosticSeverity = "info" | "warning" | "error";

/** ISO-8601 UTC timestamp with a trailing `Z`, e.g. `2026-12-27T10:00:00Z`. */
export type UtcDatetime = string;

// ---------------------------------------------------------------------------
// Generic helpers, pagination and error envelope
// ---------------------------------------------------------------------------

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface CweCount {
  cwe: string;
  count: number;
}

export interface ErrorDetail {
  code: string;
  message: string;
  details: Record<string, unknown> | null;
}

export interface ErrorResponse {
  error: ErrorDetail;
}

// ---------------------------------------------------------------------------
// Auth (§2.3)
// ---------------------------------------------------------------------------

export interface User {
  id: string;
  email: string;
  display_name: string | null;
  created_at: UtcDatetime;
}

export interface RegisterRequest {
  email: string;
  password: string;
  display_name?: string | null;
}

export interface LoginRequest {
  email: string;
  password: string;
}

// ---------------------------------------------------------------------------
// Scans and diagnostics (§2.3)
// ---------------------------------------------------------------------------

export interface Diagnostic {
  code: string;
  severity: DiagnosticSeverity;
  stage: ScanStage;
  message: string;
  file_id?: string | null;
  filename?: string | null;
  function_name?: string | null;
  details?: Record<string, unknown> | null;
}

export interface ScanSummary {
  files_total: number;
  files_scanned: number;
  files_skipped: number;
  findings_total: number;
  /** All five Severity keys, zero-filled. */
  findings_by_severity: Record<Severity, number>;
  /** Both FindingSource keys, zero-filled. */
  findings_by_source: Record<FindingSource, number>;
  findings_by_language: Partial<Record<Language, number>>;
  top_cwes: CweCount[];
  functions_total: number;
  functions_scored: number;
  functions_skipped: number;
  functions_failed: number;
  /** All three RiskBand keys, zero-filled. */
  functions_by_band: Record<RiskBand, number>;
  findings_capped: boolean;
  graph_mode: GraphMode;
  diagnostics: Diagnostic[];
}

export interface ScanListItem {
  id: string;
  status: ScanStatus;
  stage: ScanStage;
  /** Integer 0–100. */
  progress: number;
  source_kind: SourceKind;
  created_at: UtcDatetime;
  started_at: UtcDatetime | null;
  completed_at: UtcDatetime | null;
  error_message: string | null;
  summary: ScanSummary;
}

export interface ScanFileInfo {
  id: string;
  filename: string;
  language: Language;
  size_bytes: number;
  sha256: string;
}

export interface ScanDetail extends ScanListItem {
  engine_version: string;
  model_version: string | null;
  files: ScanFileInfo[];
}

export interface ScanFile extends ScanFileInfo {
  content: string;
  diagnostics: Diagnostic[];
}

export interface ScanAccepted {
  id: string;
  status: "queued";
  created_at: UtcDatetime;
}

export interface ScanFileList {
  items: ScanFile[];
}

// ---------------------------------------------------------------------------
// Health (§2.3)
// ---------------------------------------------------------------------------

export interface DatabaseCheck {
  ok: boolean;
  detail?: string | null;
}

export interface WorkerCheck {
  ok: boolean;
  queue_depth: number;
  active_scan_id: string | null;
}

export interface ModelCheck {
  ok: boolean;
  model_version: string | null;
  detail?: string | null;
}

export interface SemgrepCheck {
  ok: boolean;
  version: string | null;
  detail?: string | null;
}

export interface BanditCheck {
  ok: boolean;
  version: string | null;
  detail?: string | null;
}

export interface HealthChecks {
  database: DatabaseCheck;
  worker: WorkerCheck;
  model: ModelCheck;
  semgrep: SemgrepCheck;
  bandit: BanditCheck;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  checks: HealthChecks;
}

// ---------------------------------------------------------------------------
// Results (§2.3)
// ---------------------------------------------------------------------------

export interface Finding {
  id: string;
  scan_id: string;
  file_id: string;
  filename: string;
  language: Language;
  source: FindingSource;
  rule_id: string;
  title: string;
  message: string;
  explanation: string;
  remediation: string;
  cwe: string | null;
  severity: Severity;
  confidence: Confidence | null;
  start_line: number | null;
  end_line: number | null;
  start_col: number | null;
  end_col: number | null;
  evidence: string | null;
  metadata: Record<string, unknown>;
}

export interface TopNode {
  node_id: string;
  attention: number;
  kind: NodeKind;
  text: string;
  start_line: number | null;
  end_line: number | null;
}

export interface FunctionSummary {
  id: string;
  scan_id: string;
  file_id: string;
  filename: string;
  function_name: string;
  start_line: number;
  end_line: number;
  status: FunctionStatus;
  risk_probability: number | null;
  risk_band: RiskBand | null;
  top_nodes: TopNode[];
  diagnostics: Diagnostic[];
  model_version: string | null;
}

export interface FunctionList {
  items: FunctionSummary[];
  total: number;
}

export interface CagNode {
  id: string;
  kind: NodeKind;
  text: string;
  tokens: string[];
  start_line: number | null;
  end_line: number | null;
  start_col: number | null;
  end_col: number | null;
  is_synthetic: boolean;
  attention?: number | null;
}

export interface CagEdge {
  source: string;
  target: string;
  type: EdgeType;
  label?: string | null;
}

export interface GraphStats {
  node_count: number;
  total_edges: number;
  /** All six EdgeType keys, zero-filled. */
  edge_counts: Record<EdgeType, number>;
}

export interface CagWarning {
  code: string;
  message: string;
}

export interface CagGraph {
  schema_version: "cag-json-1";
  mode: GraphMode;
  builder_version: string;
  nodes: CagNode[];
  edges: CagEdge[];
  stats: GraphStats;
  warnings: CagWarning[];
}

export interface FunctionGraph {
  function: FunctionSummary;
  graph: CagGraph | null;
}

export interface AnalyticsSummary {
  scans_total: number;
  scans_completed: number;
  scans_partial: number;
  scans_failed: number;
  scans_in_progress: number;
  findings_total: number;
  /** All five Severity keys, zero-filled. */
  findings_by_severity: Record<Severity, number>;
  findings_by_language: Partial<Record<Language, number>>;
  top_cwes: CweCount[];
  functions_scored: number;
  functions_high_risk: number;
  recent_scans: ScanListItem[];
}

// ---------------------------------------------------------------------------
// Model card (§2.5) and GET /meta/model-card
// ---------------------------------------------------------------------------

export interface DatasetCounts {
  raw: number;
  deduped: number;
  eligible: number;
  skipped: number;
  train: number;
  validation: number;
  test: number;
}

export interface ModelCardDataset {
  name: string;
  source: string;
  license: string;
  label_definition: string;
  caveat: string;
  counts: DatasetCounts;
}

export interface ModelCardGraph {
  mode: GraphMode;
  builder_version: string;
  node_kinds: NodeKind[];
  edge_types: EdgeType[];
  caveat: string;
}

export interface ModelCardTraining {
  seed: number;
  epochs: number;
  batch_size: number;
  learning_rate: number;
  parameters: number;
  hardware: string;
  selected_threshold: number;
}

export interface ConfusionMatrix {
  tn: number;
  fp: number;
  fn: number;
  tp: number;
}

export interface EvaluationMetrics {
  accuracy: number;
  precision: number;
  recall: number;
  f1: number;
  roc_auc: number;
  pr_auc: number;
  brier: number;
  confusion_matrix: ConfusionMatrix;
}

export interface BaselineMajority {
  accuracy: number;
  f1: number;
}

export interface AblationAstOnly {
  accuracy: number;
  f1: number;
  roc_auc: number;
}

export interface ModelCardEvaluation {
  split: "test";
  metrics: EvaluationMetrics;
  baseline_majority: BaselineMajority;
  ablation_ast_only: AblationAstOnly | null;
}

export interface ModelCardCitation {
  paper: string;
  doi: string;
}

export interface ModelCard {
  schema_version: "model-card-1";
  model_version: string;
  title: string;
  summary: string;
  intended_use: string;
  out_of_scope_use: string;
  dataset: ModelCardDataset;
  graph: ModelCardGraph;
  training: ModelCardTraining;
  evaluation: ModelCardEvaluation;
  limitations: string[];
  citation: ModelCardCitation;
}

export interface RulesSummary {
  bandit_enabled: boolean;
  semgrep_rule_count: number;
}

export interface ModelCardResponse {
  available: boolean;
  model_version: string | null;
  model_card: ModelCard | null;
  graph_mode: GraphMode | null;
  rules_summary: RulesSummary;
}

// ---------------------------------------------------------------------------
// JSON report (§2.3)
// ---------------------------------------------------------------------------

export interface ReportScan {
  id: string;
  status: ScanStatus;
  created_at: UtcDatetime;
  completed_at: UtcDatetime | null;
  engine_version: string;
  model_version: string | null;
}

export interface ReportLimits {
  max_files: number;
  max_total_bytes: number;
  allowed_extensions: string[];
}

export interface ReportScope {
  source_kind: SourceKind;
  files: ScanFileInfo[];
  limits: ReportLimits;
}

export interface ReportMethodology {
  graph_mode: GraphMode;
  builder_version: string;
  model_version: string | null;
  model_card: ModelCard | null;
  statement: string;
  limitations: string[];
}

export interface ScanReport {
  report_version: "1.0";
  generated_at: UtcDatetime;
  scan: ReportScan;
  scope: ReportScope;
  summary: ScanSummary;
  findings: Finding[];
  functions: FunctionSummary[];
  methodology: ReportMethodology;
}
