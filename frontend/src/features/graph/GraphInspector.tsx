import { useMemo } from "react";

import type { CagGraph } from "@/lib/api";

import {
  EDGE_TYPE_LABELS,
  NODE_KIND_LABELS,
  formatAttention,
  formatLineRange,
} from "./constants";
import { listEdges, type GraphSelection } from "./graphModel";
import styles from "./graph.module.css";

export interface GraphInspectorProps {
  graph: CagGraph;
  selection: GraphSelection | null;
}

/** Details panel for the selected node or edge. */
export function GraphInspector({ graph, selection }: GraphInspectorProps) {
  const edges = useMemo(() => listEdges(graph), [graph]);
  const nodeById = useMemo(() => {
    const map = new Map(graph.nodes.map((node) => [node.id, node]));
    return map;
  }, [graph]);

  const selectedNode =
    selection?.kind === "node" ? (nodeById.get(selection.id) ?? null) : null;
  const selectedEdge =
    selection?.kind === "edge"
      ? (edges.find((edge) => edge.key === selection.key) ?? null)
      : null;

  return (
    <section
      className={`${styles["cg-graph-panel"]} ${styles["cg-graph-inspector"]}`}
      aria-labelledby="cg-graph-inspector-title"
    >
      <h3
        id="cg-graph-inspector-title"
        className={styles["cg-graph-panel__title"]}
      >
        Inspector
      </h3>

      {selectedNode && (
        <>
          <code className={styles["cg-graph-inspector__code"]}>
            {selectedNode.text}
          </code>
          <dl className={styles["cg-graph-inspector__dl"]}>
            <dt>Kind</dt>
            <dd>{NODE_KIND_LABELS[selectedNode.kind]}</dd>
            <dt>ID</dt>
            <dd>
              <code>{selectedNode.id}</code>
            </dd>
            <dt>Lines</dt>
            <dd>
              {formatLineRange(
                selectedNode.start_line,
                selectedNode.end_line,
              )}
            </dd>
            <dt>Synthetic</dt>
            <dd>{selectedNode.is_synthetic ? "Yes" : "No"}</dd>
            <dt>Attention</dt>
            <dd>{formatAttention(selectedNode.attention)}</dd>
          </dl>
          <div>
            <span className={styles["cg-graph-panel__hint"]}>Tokens</span>
            {selectedNode.tokens.length === 0 ? (
              <p className={styles["cg-graph-panel__hint"]}>No tokens</p>
            ) : (
              <ul
                className={styles["cg-graph-inspector__tokens"]}
                aria-label="Node tokens"
              >
                {selectedNode.tokens.map((token, index) => (
                  <li
                    key={`${token}-${index}`}
                    className={styles["cg-graph-inspector__token"]}
                  >
                    {token}
                  </li>
                ))}
              </ul>
            )}
          </div>
        </>
      )}

      {selectedEdge && (
        <>
          <p className={styles["cg-graph-inspector__code"]}>
            {`${nodeById.get(selectedEdge.source)?.text ?? selectedEdge.source} (${selectedEdge.source}) \u2192 ${nodeById.get(selectedEdge.target)?.text ?? selectedEdge.target} (${selectedEdge.target})`}
          </p>
          <dl className={styles["cg-graph-inspector__dl"]}>
            <dt>Type</dt>
            <dd>
              {EDGE_TYPE_LABELS[selectedEdge.type]} ({selectedEdge.type})
            </dd>
            <dt>Label</dt>
            <dd>{selectedEdge.label ? selectedEdge.label : "\u2014"}</dd>
            <dt>Source</dt>
            <dd>
              <code>{selectedEdge.source}</code>
              {nodeById.get(selectedEdge.source) && (
                <>
                  {" \u2014 "}
                  {nodeById.get(selectedEdge.source)?.text}
                </>
              )}
            </dd>
            <dt>Target</dt>
            <dd>
              <code>{selectedEdge.target}</code>
              {nodeById.get(selectedEdge.target) && (
                <>
                  {" \u2014 "}
                  {nodeById.get(selectedEdge.target)?.text}
                </>
              )}
            </dd>
          </dl>
        </>
      )}

      {!selectedNode && !selectedEdge && (
        <p className={styles["cg-graph-panel__hint"]}>
          Select a node or edge in the graph, table, or top-nodes list to inspect
          its details.
        </p>
      )}
    </section>
  );
}
