/**
 * Semantic colour helpers (owner W8).
 *
 * Every surface, graph renderer, code marker and report uses these mappings so
 * that a severity, risk band, edge type or node kind always has the same colour.
 * Values mirror the CSS custom properties in `src/styles/tokens.css`.
 */

import type {
  Confidence,
  EdgeType,
  NodeKind,
  RiskBand,
  ScanStatus,
  Severity,
} from "./api/types";

export const severityColors: Readonly<Record<Severity, string>> = {
  critical: "#991b1b",
  high: "#c2410c",
  medium: "#854d0e",
  low: "#0369a1",
  info: "#475569",
};

export const riskBandColors: Readonly<Record<RiskBand, string>> = {
  low: "#15803d",
  medium: "#a64a08",
  high: "#b91c1c",
};

export const confidenceColors: Readonly<Record<Confidence, string>> = {
  high: "#166534",
  medium: "#854d0e",
  low: "#475569",
};

export const scanStatusColors: Readonly<Record<ScanStatus, string>> = {
  queued: "#475569",
  running: "#1d4ed8",
  completed: "#15803d",
  partial: "#b45309",
  failed: "#b91c1c",
};

export const edgeTypeColors: Readonly<Record<EdgeType, string>> = {
  ast: "#64748b",
  cfg: "#7c3aed",
  control: "#dc2626",
  data: "#0891b2",
  dom: "#d97706",
  postdom: "#db2777",
};

export const nodeKindColors: Readonly<Record<NodeKind, string>> = {
  entry: "#0f766e",
  exit: "#475569",
  declaration: "#6d28d9",
  assignment: "#2563eb",
  call: "#dc2626",
  if: "#d97706",
  loop: "#db2777",
  switch: "#9333ea",
  return: "#0891b2",
  jump: "#b45309",
  "block-other": "#64748b",
  "expression-other": "#16a34a",
};

export function severityColor(severity: Severity): string {
  return severityColors[severity];
}

export function riskBandColor(band: RiskBand): string {
  return riskBandColors[band];
}

export function confidenceColor(confidence: Confidence): string {
  return confidenceColors[confidence];
}

export function scanStatusColor(status: ScanStatus): string {
  return scanStatusColors[status];
}

export function edgeTypeColor(type: EdgeType): string {
  return edgeTypeColors[type];
}

export function nodeKindColor(kind: NodeKind): string {
  return nodeKindColors[kind];
}

/**
 * The CSS custom-property equivalents of the JS colour maps above. Use the
 * `var(...)` strings in inline styles and stylesheets when a theme-aware value
 * is preferred; use the helper functions for Cytoscape, CodeMirror and canvas
 * APIs that require a concrete colour string.
 */
export const colorCssVariables = {
  severity: {
    critical: "var(--color-severity-critical)",
    high: "var(--color-severity-high)",
    medium: "var(--color-severity-medium)",
    low: "var(--color-severity-low)",
    info: "var(--color-severity-info)",
  },
  riskBand: {
    low: "var(--color-risk-low)",
    medium: "var(--color-risk-medium)",
    high: "var(--color-risk-high)",
  },
  confidence: {
    high: "var(--color-confidence-high)",
    medium: "var(--color-confidence-medium)",
    low: "var(--color-confidence-low)",
  },
  scanStatus: {
    queued: "var(--color-status-queued)",
    running: "var(--color-status-running)",
    completed: "var(--color-status-completed)",
    partial: "var(--color-status-partial)",
    failed: "var(--color-status-failed)",
  },
  edgeType: {
    ast: "var(--color-edge-ast)",
    cfg: "var(--color-edge-cfg)",
    control: "var(--color-edge-control)",
    data: "var(--color-edge-data)",
    dom: "var(--color-edge-dom)",
    postdom: "var(--color-edge-postdom)",
  },
  nodeKind: {
    entry: "var(--color-node-entry)",
    exit: "var(--color-node-exit)",
    declaration: "var(--color-node-declaration)",
    assignment: "var(--color-node-assignment)",
    call: "var(--color-node-call)",
    if: "var(--color-node-if)",
    loop: "var(--color-node-loop)",
    switch: "var(--color-node-switch)",
    return: "var(--color-node-return)",
    jump: "var(--color-node-jump)",
    "block-other": "var(--color-node-block-other)",
    "expression-other": "var(--color-node-expression-other)",
  },
} as const;
