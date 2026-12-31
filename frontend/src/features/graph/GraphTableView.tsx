import { useMemo, useState } from "react";

import { edgeTypeColor, nodeKindColor } from "@/lib/colors";
import { cx } from "@/lib/cx";
import type { CagGraph, CagNode } from "@/lib/api";

import {
  DASHED_EDGE_TYPES,
  EDGE_TYPES,
  EDGE_TYPE_LABELS,
  NODE_KIND_LABELS,
  formatAttention,
  formatLineRange,
} from "./constants";
import {
  edgeInAttentionFocus,
  listEdges,
  type AttentionEntry,
  type EdgeTypeVisibility,
  type GraphSelection,
} from "./graphModel";
import styles from "./graph.module.css";

export interface GraphTableViewProps {
  graph: CagGraph;
  visibility: EdgeTypeVisibility;
  attentionFocus: boolean;
  topNodes: readonly AttentionEntry[];
  selection: GraphSelection | null;
  onSelect: (selection: GraphSelection) => void;
}

/** Accessible table fallback for the Cytoscape canvas. */
export function GraphTableView({
  graph,
  visibility,
  attentionFocus,
  topNodes,
  selection,
  onSelect,
}: GraphTableViewProps) {
  const [filter, setFilter] = useState("");
  const query = filter.trim().toLowerCase();

  const edges = useMemo(() => listEdges(graph), [graph]);
  const nodeById = useMemo(() => {
    const map = new Map<string, CagNode>();
    for (const node of graph.nodes) {
      if (!map.has(node.id)) {
        map.set(node.id, node);
      }
    }
    return map;
  }, [graph]);
  const topNodeIds = useMemo(
    () => new Set(topNodes.map((entry) => entry.nodeId)),
    [topNodes],
  );

  const visibleEdges = useMemo(
    () => edges.filter((edge) => visibility[edge.type]),
    [edges, visibility],
  );

  const filteredNodes = useMemo(() => {
    if (!query) {
      return graph.nodes;
    }
    return graph.nodes.filter((node) => {
      const haystack = [
        node.id,
        node.text,
        node.kind,
        NODE_KIND_LABELS[node.kind],
        formatLineRange(node.start_line, node.end_line),
        formatAttention(node.attention),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });
  }, [graph.nodes, query]);

  const filteredEdges = useMemo(() => {
    if (!query) {
      return visibleEdges;
    }
    return visibleEdges.filter((edge) => {
      const source = nodeById.get(edge.source);
      const target = nodeById.get(edge.target);
      const haystack = [
        edge.source,
        edge.target,
        source?.text ?? "",
        target?.text ?? "",
        edge.type,
        EDGE_TYPE_LABELS[edge.type],
        edge.label ?? "",
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(query);
    });
  }, [visibleEdges, query, nodeById]);

  const selectedNodeId = selection?.kind === "node" ? selection.id : null;
  const selectedEdgeKey = selection?.kind === "edge" ? selection.key : null;

  return (
    <div className={styles["cg-graph-table-wrap"]}>
      <div className={styles["cg-graph-table__filter"]}>
        <label
          className={styles["cg-graph-toolbar__label"]}
          htmlFor="cg-graph-table-filter"
        >
          Filter table
        </label>
        <input
          id="cg-graph-table-filter"
          className={styles["cg-graph-toolbar__select"]}
          type="search"
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
          placeholder="Filter by id, text, kind or type"
        />
      </div>

      <table className={styles["cg-graph-table"]}>
        <caption>
          Graph nodes ({filteredNodes.length} of {graph.nodes.length})
        </caption>
        <thead>
          <tr>
            <th scope="col">ID</th>
            <th scope="col">Kind</th>
            <th scope="col">Lines</th>
            <th scope="col">Text</th>
            <th scope="col">Synthetic</th>
            <th scope="col">Attention</th>
          </tr>
        </thead>
        <tbody>
          {filteredNodes.length === 0 ? (
            <tr>
              <td colSpan={6} className={styles["cg-graph-table__empty"]}>
                No nodes match the filter.
              </td>
            </tr>
          ) : (
            filteredNodes.map((node) => {
              const isSelected = selectedNodeId === node.id;
              const isTop = topNodeIds.has(node.id);
              return (
                <tr
                  key={node.id}
                  className={cx(
                    isSelected && styles["cg-graph-table__row--selected"],
                    attentionFocus &&
                      (isTop
                        ? styles["cg-graph-table__row--highlight"]
                        : styles["cg-graph-table__row--dim"]),
                  )}
                  data-node-id={node.id}
                >
                  <td>
                    <button
                      type="button"
                      className={styles["cg-graph-table__row-button"]}
                      aria-pressed={isSelected}
                      onClick={() => onSelect({ kind: "node", id: node.id })}
                    >
                      {node.id}
                    </button>
                  </td>
                  <td>
                    <span className={styles["cg-graph-table__kind"]}>
                      <span
                        className={styles["cg-graph-table__swatch"]}
                        style={{ backgroundColor: nodeKindColor(node.kind) }}
                        aria-hidden="true"
                      />
                      {NODE_KIND_LABELS[node.kind]}
                    </span>
                  </td>
                  <td>{formatLineRange(node.start_line, node.end_line)}</td>
                  <td className={styles["cg-graph-table__code"]}>{node.text}</td>
                  <td>{node.is_synthetic ? "Yes" : "No"}</td>
                  <td>{formatAttention(node.attention)}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>

      <table className={styles["cg-graph-table"]}>
        <caption>
          Graph edges ({filteredEdges.length} of {edges.length} total,{" "}
          {visibleEdges.length} visible)
        </caption>
        <thead>
          <tr>
            <th scope="col">Edge</th>
            <th scope="col">Source</th>
            <th scope="col">Target</th>
            <th scope="col">Type</th>
            <th scope="col">Label</th>
          </tr>
        </thead>
        <tbody>
          {filteredEdges.length === 0 ? (
            <tr>
              <td colSpan={5} className={styles["cg-graph-table__empty"]}>
                No edges are visible with the current filters.
              </td>
            </tr>
          ) : (
            filteredEdges.map((edge) => {
              const isSelected = selectedEdgeKey === edge.key;
              const inFocus = edgeInAttentionFocus(edge, topNodeIds);
              const source = nodeById.get(edge.source);
              const target = nodeById.get(edge.target);
              return (
                <tr
                  key={edge.key}
                  className={cx(
                    isSelected && styles["cg-graph-table__row--selected"],
                    attentionFocus &&
                      (inFocus
                        ? styles["cg-graph-table__row--highlight"]
                        : styles["cg-graph-table__row--dim"]),
                  )}
                  data-edge-key={edge.key}
                >
                  <td>
                    <button
                      type="button"
                      className={styles["cg-graph-table__row-button"]}
                      aria-pressed={isSelected}
                      aria-label={`Inspect edge ${edge.source} to ${edge.target} (${edge.type})`}
                      onClick={() => onSelect({ kind: "edge", key: edge.key })}
                    >
                      Inspect
                    </button>
                  </td>
                  <td className={styles["cg-graph-table__code"]}>
                    <button
                      type="button"
                      className={styles["cg-graph-table__row-button"]}
                      aria-pressed={selectedNodeId === edge.source}
                      onClick={() =>
                        onSelect({ kind: "node", id: edge.source })
                      }
                    >
                      {edge.source}
                    </button>
                    {source && (
                      <>
                        {" "}
                        <span>{source.text}</span>
                      </>
                    )}
                  </td>
                  <td className={styles["cg-graph-table__code"]}>
                    <button
                      type="button"
                      className={styles["cg-graph-table__row-button"]}
                      aria-pressed={selectedNodeId === edge.target}
                      onClick={() =>
                        onSelect({ kind: "node", id: edge.target })
                      }
                    >
                      {edge.target}
                    </button>
                    {target && (
                      <>
                        {" "}
                        <span>{target.text}</span>
                      </>
                    )}
                  </td>
                  <td>
                    <span className={styles["cg-graph-table__kind"]}>
                      <span
                        className={cx(
                          styles["cg-graph-edge-count-swatch"],
                          DASHED_EDGE_TYPES.has(edge.type) &&
                            styles["cg-graph-edge-count-swatch--dashed"],
                        )}
                        style={{ borderTopColor: edgeTypeColor(edge.type) }}
                        aria-hidden="true"
                      />
                      {EDGE_TYPE_LABELS[edge.type]}
                    </span>
                  </td>
                  <td>{edge.label ?? "\u2014"}</td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}

/** Keep the full edge-type list referenced for legend parity tests. */
export const GRAPH_TABLE_EDGE_TYPES = EDGE_TYPES;
