import type { EdgeType, NodeKind } from "@/lib/api";

/**
 * Graph vocabulary used across the Graph Explorer (owner W10).
 * The order matches `docs/cag-design.md` and the stats in `CagGraph.stats`.
 */
export const EDGE_TYPES: readonly EdgeType[] = [
  "ast",
  "cfg",
  "control",
  "data",
  "dom",
  "postdom",
];

export const NODE_KINDS: readonly NodeKind[] = [
  "entry",
  "exit",
  "declaration",
  "assignment",
  "call",
  "if",
  "loop",
  "switch",
  "return",
  "jump",
  "block-other",
  "expression-other",
];

export const EDGE_TYPE_LABELS: Readonly<Record<EdgeType, string>> = {
  ast: "AST",
  cfg: "CFG",
  control: "Control",
  data: "Data",
  dom: "Dominator",
  postdom: "Post-dominator",
};

export const EDGE_TYPE_DESCRIPTIONS: Readonly<Record<EdgeType, string>> = {
  ast: "AST hierarchy (parent statement → child statement)",
  cfg: "Control-flow transitions (solid line; true/false labels)",
  control: "Control dependence from the post-dominator frontier",
  data: "Reaching-definition data flow (full-mode graphs only)",
  dom: "Immediate dominator tree (rooted at ENTRY)",
  postdom: "Immediate post-dominator tree (rooted at EXIT)",
};

export const NODE_KIND_LABELS: Readonly<Record<NodeKind, string>> = {
  entry: "Entry (synthetic)",
  exit: "Exit (synthetic)",
  declaration: "Declaration",
  assignment: "Assignment",
  call: "Call",
  if: "If",
  loop: "Loop",
  switch: "Switch",
  return: "Return",
  jump: "Jump",
  "block-other": "Block / label",
  "expression-other": "Expression",
};

/** Minimum non-cfg edges that use a dashed line in the canvas. */
export const DASHED_EDGE_TYPES: ReadonlySet<EdgeType> = new Set([
  "ast",
  "control",
  "data",
  "dom",
  "postdom",
]);

/** Maximum number of top nodes highlighted by Attention focus. */
export const MAX_ATTENTION_TOP_N = 10;

/** Short node label rendered on the canvas; the inspector shows the full text. */
export function truncateNodeText(text: string, max = 34): string {
  const normalized = text.replace(/\s+/g, " ").trim();
  if (normalized.length <= max) {
    return normalized;
  }
  return `${normalized.slice(0, Math.max(0, max - 1))}\u2026`;
}

/** Line range label used in labels, inspector and tables. */
export function formatLineRange(
  start: number | null | undefined,
  end: number | null | undefined,
): string {
  if (start === null || start === undefined) {
    return end === null || end === undefined ? "no line info" : `L${end}`;
  }
  if (end === null || end === undefined || end === start) {
    return `L${start}`;
  }
  return `L${start}\u2013${end}`;
}

/** Attention weights are small probabilities; show three significant digits. */
export function formatAttention(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "not scored";
  }
  if (value === 0) {
    return "0.000";
  }
  const abs = Math.abs(value);
  if (abs >= 0.01) {
    return value.toFixed(3);
  }
  if (abs >= 0.0001) {
    return value.toPrecision(3);
  }
  return value.toExponential(2);
}

/** Fixed radius range for attention-scaled nodes (px). */
export const ATTENTION_MIN_SIZE = 22;
export const ATTENTION_MAX_SIZE = 46;

export function nodeSizeForAttention(
  attention: number | null | undefined,
  hasAttention: boolean,
): number {
  if (!hasAttention || attention === null || attention === undefined || !Number.isFinite(attention)) {
    return 28;
  }
  const clamped = Math.min(1, Math.max(0, attention));
  return ATTENTION_MIN_SIZE + (ATTENTION_MAX_SIZE - ATTENTION_MIN_SIZE) * Math.sqrt(clamped);
}
