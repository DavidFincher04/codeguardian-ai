import type {
  CagEdge,
  CagGraph,
  CagNode,
  EdgeType,
} from "@/lib/api";

import { EDGE_TYPES, MAX_ATTENTION_TOP_N } from "./constants";

export type EdgeTypeVisibility = Record<EdgeType, boolean>;

/** Current selection in the graph canvas / table / side lists. */
export type GraphSelection =
  | { kind: "node"; id: string }
  | { kind: "edge"; key: string };

export interface EdgeRecord extends CagEdge {
  /** Stable table/canvas key; CAG edges have no id of their own. */
  key: string;
  sourceIndex: number;
  targetIndex: number;
}

/**
 * Lists edges in graph order with a deterministic key (`edge-<index>-<type>`).
 * Parallel edges (same source/target, different types) are preserved.
 */
export function listEdges(graph: CagGraph): EdgeRecord[] {
  const indexById = new Map<string, number>();
  graph.nodes.forEach((node, index) => {
    if (!indexById.has(node.id)) {
      indexById.set(node.id, index);
    }
  });
  return graph.edges.map((edge, index) => ({
    ...edge,
    key: `edge-${index}-${edge.type}`,
    sourceIndex: indexById.get(edge.source) ?? -1,
    targetIndex: indexById.get(edge.target) ?? -1,
  }));
}

export function countRenderedEdges(
  edges: readonly EdgeRecord[],
  visibility: EdgeTypeVisibility,
): number {
  let count = 0;
  for (const edge of edges) {
    if (visibility[edge.type]) {
      count += 1;
    }
  }
  return count;
}

/** True when at least one node carries a finite numeric attention weight. */
export function graphHasAttention(graph: CagGraph): boolean {
  return graph.nodes.some(
    (node) => typeof node.attention === "number" && Number.isFinite(node.attention),
  );
}

/**
 * Primary attention toggle eligibility: scoring exists (the function is
 * `scored`), the graph is full-mode (lite graphs carry no scoring) and the
 * graph has finite attention weights. Skipped/failed functions never get the
 * toggle.
 */
export function canUseAttentionFocus(graph: CagGraph, status: string): boolean {
  return status === "scored" && graph.mode !== "lite" && graphHasAttention(graph);
}

export interface AttentionEntry {
  nodeId: string;
  attention: number;
}

/**
 * Top attention node ids, at most `MAX_ATTENTION_TOP_N`.
 *
 * Uses `function.top_nodes` (highest first, filtered to nodes present in the
 * graph). If `top_nodes` is empty, falls back to the nodes with the highest
 * `attention` weight in the graph, with `top_nodes`-like order independent
 * ties broken by node id.
 */
export function attentionTopNodes(
  graph: CagGraph,
  topNodes: readonly { node_id: string; attention: number }[],
): AttentionEntry[] {
  const graphIds = new Set(graph.nodes.map((node) => node.id));
  const seen = new Set<string>();
  const result: AttentionEntry[] = [];
  const sortedTop = [...topNodes].sort((a, b) => b.attention - a.attention);
  for (const top of sortedTop) {
    if (!graphIds.has(top.node_id) || seen.has(top.node_id)) {
      continue;
    }
    seen.add(top.node_id);
    result.push({ nodeId: top.node_id, attention: top.attention });
    if (result.length >= MAX_ATTENTION_TOP_N) {
      break;
    }
  }
  if (result.length > 0) {
    return result;
  }
  const fallback: AttentionEntry[] = graph.nodes
    .filter(
      (node): node is CagNode & { attention: number } =>
        typeof node.attention === "number" && Number.isFinite(node.attention),
    )
    .map((node) => ({ nodeId: node.id, attention: node.attention }))
    .sort((a, b) => b.attention - a.attention || a.nodeId.localeCompare(b.nodeId));
  return fallback.slice(0, MAX_ATTENTION_TOP_N);
}

/** Whether an edge is visible under attention focus (endpoints must both be top nodes). */
export function edgeInAttentionFocus(
  edge: CagEdge,
  topNodeIds: ReadonlySet<string>,
): boolean {
  return topNodeIds.has(edge.source) && topNodeIds.has(edge.target);
}

export function allEdgeTypesVisible(): EdgeTypeVisibility {
  return EDGE_TYPES.reduce((acc, type) => {
    acc[type] = true;
    return acc;
  }, {} as EdgeTypeVisibility);
}

/** Per-type counts from the actual edges (used when fixture stats drift). */
export function computeEdgeTypeCounts(
  edges: readonly CagEdge[],
): Record<EdgeType, number> {
  const counts = EDGE_TYPES.reduce((acc, type) => {
    acc[type] = 0;
    return acc;
  }, {} as Record<EdgeType, number>);
  for (const edge of edges) {
    if (EDGE_TYPES.includes(edge.type)) {
      counts[edge.type] += 1;
    }
  }
  return counts;
}
