import { describe, expect, it } from "vitest";

import {
  ATTENTION_MAX_SIZE,
  ATTENTION_MIN_SIZE,
  EDGE_TYPES,
  MAX_ATTENTION_TOP_N,
  formatAttention,
  formatLineRange,
  nodeSizeForAttention,
  truncateNodeText,
} from "../constants";
import {
  allEdgeTypesVisible,
  attentionTopNodes,
  canUseAttentionFocus,
  computeEdgeTypeCounts,
  countRenderedEdges,
  edgeInAttentionFocus,
  graphHasAttention,
  listEdges,
  type EdgeTypeVisibility,
} from "../graphModel";
import {
  classifyFunction,
  makeGraph,
  makeLiteGraph,
  makeNoAttentionGraph,
  sampleGraph,
} from "./graphTestUtils";

describe("graphModel", () => {
  it("keys edges in graph order and preserves parallel edges", () => {
    const edges = listEdges(sampleGraph);
    expect(edges).toHaveLength(24);
    expect(edges[0]).toMatchObject({
      key: "edge-0-ast",
      source: "n_loop_while",
      target: "n_cond_loop",
      type: "ast",
      sourceIndex: 3,
      targetIndex: 4,
    });
    expect(edges[23].key).toBe("edge-23-postdom");

    // Parallel n_switch -> n_assign_score edges keep distinct keys per type.
    const parallel = edges.filter(
      (edge) => edge.source === "n_switch" && edge.target === "n_assign_score",
    );
    expect(parallel.map((edge) => edge.key)).toEqual([
      "edge-8-cfg",
      "edge-20-dom",
    ]);
  });

  it("computes per-type counts from actual edges", () => {
    const counts = computeEdgeTypeCounts(sampleGraph.edges);
    expect(counts).toEqual({
      ast: 4,
      cfg: 10,
      control: 3,
      data: 3,
      dom: 2,
      postdom: 2,
    });
    expect(counts).toEqual(sampleGraph.stats.edge_counts);
  });

  it("starts with every edge type visible and counts rendered edges", () => {
    const visibility = allEdgeTypesVisible();
    expect(EDGE_TYPES.every((type) => visibility[type])).toBe(true);

    const edges = listEdges(sampleGraph);
    expect(countRenderedEdges(edges, visibility)).toBe(24);
    expect(countRenderedEdges(edges, { ...visibility, cfg: false })).toBe(14);
    expect(countRenderedEdges(edges, { ...visibility, data: false })).toBe(21);
  });

  it("detects finite attention weights and focus eligibility", () => {
    expect(graphHasAttention(sampleGraph)).toBe(true);
    expect(graphHasAttention(makeNoAttentionGraph())).toBe(false);
    expect(graphHasAttention(makeLiteGraph())).toBe(false);

    expect(canUseAttentionFocus(sampleGraph, "scored")).toBe(true);
    expect(canUseAttentionFocus(sampleGraph, "skipped")).toBe(false);
    expect(canUseAttentionFocus(sampleGraph, "failed")).toBe(false);
    expect(canUseAttentionFocus(sampleGraph, "")).toBe(false);
    expect(canUseAttentionFocus(makeLiteGraph(), "scored")).toBe(false);
    expect(canUseAttentionFocus(makeNoAttentionGraph(), "scored")).toBe(false);
  });

  it("selects the top attention nodes from function top_nodes", () => {
    const top = attentionTopNodes(sampleGraph, classifyFunction.top_nodes);
    expect(top).toEqual([
      { nodeId: "n_call_weight", attention: 0.132 },
      { nodeId: "n_switch", attention: 0.119 },
      { nodeId: "n_if_high", attention: 0.108 },
      { nodeId: "n_assign_score", attention: 0.096 },
    ]);
  });

  it("filters unknown/duplicate top nodes, sorts descending and caps at 10", () => {
    const mixed = attentionTopNodes(sampleGraph, [
      { node_id: "n_switch", attention: 0.1 },
      { node_id: "missing", attention: 0.9 },
      { node_id: "n_switch", attention: 0.1 },
      { node_id: "n_if_high", attention: 0.3 },
    ]);
    expect(mixed).toEqual([
      { nodeId: "n_if_high", attention: 0.3 },
      { nodeId: "n_switch", attention: 0.1 },
    ]);

    const many = attentionTopNodes(
      sampleGraph,
      sampleGraph.nodes.map((node, index) => ({
        node_id: node.id,
        attention: index / 100,
      })),
    );
    expect(many).toHaveLength(MAX_ATTENTION_TOP_N);
    expect(many[0].attention).toBeGreaterThan(many[1].attention);
    expect(many.at(-1)?.attention).toBeGreaterThanOrEqual(0.03);
  });

  it("falls back to highest node attention when top_nodes is empty", () => {
    const fallback = attentionTopNodes(sampleGraph, []);
    expect(fallback).toHaveLength(10);
    expect(fallback[0]).toEqual({ nodeId: "n_call_weight", attention: 0.132 });
    expect(fallback.at(-1)).toEqual({
      nodeId: "n_decl_score",
      attention: 0.051,
    });
    const ids = fallback.map((entry) => entry.nodeId);
    expect(ids).not.toContain("n_entry");
    expect(ids).not.toContain("n_decl_i");
    expect(ids).not.toContain("n_exit");

    expect(attentionTopNodes(makeNoAttentionGraph(), [])).toEqual([]);
  });

  it("treats an edge as in focus only when both endpoints are top nodes", () => {
    const edge = {
      source: "n_switch",
      target: "n_assign_score",
      type: "cfg" as const,
    };
    expect(
      edgeInAttentionFocus(edge, new Set(["n_switch", "n_assign_score"])),
    ).toBe(true);
    expect(edgeInAttentionFocus(edge, new Set(["n_switch"]))).toBe(false);
    expect(edgeInAttentionFocus(edge, new Set())).toBe(false);
  });

  it("ignores null attention when computing fallback top nodes", () => {
    const graph = makeGraph({
      nodes: sampleGraph.nodes.map((node) =>
        node.id === "n_call_weight" ? { ...node, attention: null } : node,
      ),
    });
    const fallback = attentionTopNodes(graph, []);
    expect(fallback[0]?.nodeId).toBe("n_switch");
    expect(fallback.some((entry) => entry.nodeId === "n_call_weight")).toBe(
      false,
    );
  });

  it("counts rendered edges with a partial visibility map", () => {
    const visibility: EdgeTypeVisibility = {
      ast: true,
      cfg: true,
      control: true,
      data: false,
      dom: false,
      postdom: true,
    };
    const edges = listEdges(sampleGraph);
    expect(countRenderedEdges(edges, visibility)).toBe(19);
  });
});

describe("graph formatting helpers", () => {
  it("formats attention weights and unscored values", () => {
    expect(formatAttention(null)).toBe("not scored");
    expect(formatAttention(undefined)).toBe("not scored");
    expect(formatAttention(Number.NaN)).toBe("not scored");
    expect(formatAttention(0)).toBe("0.000");
    expect(formatAttention(0.132)).toBe("0.132");
    expect(formatAttention(0.0042)).toBe("0.00420");
    expect(formatAttention(0.00005)).toBe("5.00e-5");
  });

  it("formats line ranges", () => {
    expect(formatLineRange(31, 31)).toBe("L31");
    expect(formatLineRange(30, 57)).toBe("L30\u201357");
    expect(formatLineRange(5, null)).toBe("L5");
    expect(formatLineRange(undefined, 9)).toBe("L9");
    expect(formatLineRange(null, null)).toBe("no line info");
    expect(formatLineRange(undefined, undefined)).toBe("no line info");
  });

  it("truncates node text with whitespace normalization", () => {
    expect(truncateNodeText("  weight(c)  ")).toBe("weight(c)");
    expect(truncateNodeText("a   b\nc")).toBe("a b c");
    expect(truncateNodeText("abcdefghij", 5)).toBe("abcd\u2026");
  });

  it("scales node size with attention within fixed bounds", () => {
    expect(nodeSizeForAttention(null, true)).toBe(28);
    expect(nodeSizeForAttention(0.5, false)).toBe(28);
    expect(nodeSizeForAttention(-1, true)).toBe(ATTENTION_MIN_SIZE);
    expect(nodeSizeForAttention(10, true)).toBe(ATTENTION_MAX_SIZE);
    const low = nodeSizeForAttention(0.1, true);
    const high = nodeSizeForAttention(0.5, true);
    expect(low).toBeGreaterThan(28);
    expect(high).toBeGreaterThan(low);
    expect(high).toBeLessThanOrEqual(ATTENTION_MAX_SIZE);
  });
});
