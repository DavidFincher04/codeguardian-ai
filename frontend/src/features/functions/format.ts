/** Formatting helpers for the Functions feature (owner W9). */

import type {
  DiagnosticSeverity,
  FunctionStatus,
  NodeKind,
  RiskBand,
} from "@/lib/api/types";

export const FUNCTION_STATUS_LABELS: Readonly<Record<FunctionStatus, string>> = {
  scored: "Scored",
  skipped: "Skipped",
  failed: "Failed",
};

export const RISK_BAND_LABELS: Readonly<Record<RiskBand, string>> = {
  low: "Low risk",
  medium: "Medium risk",
  high: "High (demo)",
};

/** Shared caveat shown next to risk-band summaries and tables. */
export const RISK_BAND_DEMO_CAVEAT =
  "Demo signal: on its held-out test split the bundled cag-gnn-v1 model performs near random (ROC-AUC 0.53, 95% CI 0.49\u20130.57; accuracy 0.51; F1 0.50) and scores below the majority-class baseline (accuracy 0.56). Risk bands are not a working vulnerability detector.";

export const NODE_KIND_LABELS: Readonly<Record<NodeKind, string>> = {
  entry: "Entry",
  exit: "Exit",
  declaration: "Declaration",
  assignment: "Assignment",
  call: "Call",
  if: "If",
  loop: "Loop",
  switch: "Switch",
  return: "Return",
  jump: "Jump",
  "block-other": "Block",
  "expression-other": "Expression",
};

export const DIAGNOSTIC_SEVERITY_LABELS: Readonly<
  Record<DiagnosticSeverity, string>
> = {
  info: "Info",
  warning: "Warning",
  error: "Error",
};

/** Format a 0..1 risk probability for display, e.g. "0.873" or "Not scored". */
export function formatRiskProbability(value: number | null): string {
  if (value === null || !Number.isFinite(value)) {
    return "Not scored";
  }
  return value.toFixed(3);
}

/** Percentage form of a 0..1 probability, or null when unavailable. */
export function formatRiskPercent(value: number | null): string | null {
  if (value === null || !Number.isFinite(value)) {
    return null;
  }
  return `${(value * 100).toFixed(1)}%`;
}

/** Compact top-node summary: strongest attention node kind plus its attention. */
export function summarizeTopNode(
  topNodes: { kind: NodeKind; attention: number; start_line: number | null }[],
): string {
  if (topNodes.length === 0) {
    return "No top nodes";
  }
  const first = topNodes[0];
  const kind = NODE_KIND_LABELS[first.kind] ?? first.kind;
  const line =
    first.start_line !== null ? ` (line ${first.start_line})` : "";
  const attention = Number.isFinite(first.attention)
    ? first.attention.toFixed(3)
    : "\u2014";
  return `${kind}${line} \u00b7 attention ${attention}`;
}

export function formatFunctionLines(
  startLine: number,
  endLine: number,
): string {
  return startLine === endLine ? `Line ${startLine}` : `${startLine}\u2013${endLine}`;
}

export function formatLineRange(
  startLine: number | null,
  endLine: number | null,
): string {
  if (startLine === null) {
    return "Line not specified";
  }
  if (endLine === null || endLine === startLine) {
    return `Line ${startLine}`;
  }
  return `Lines ${startLine}\u2013${endLine}`;
}
