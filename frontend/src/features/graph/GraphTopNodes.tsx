import { useMemo } from "react";

import type { CagGraph } from "@/lib/api";

import {
  NODE_KIND_LABELS,
  formatAttention,
  formatLineRange,
  truncateNodeText,
} from "./constants";
import type { AttentionEntry } from "./graphModel";
import styles from "./graph.module.css";

export interface GraphTopNodesProps {
  graph: CagGraph;
  topNodes: readonly AttentionEntry[];
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
}

/** Side list of top attention nodes; clicking selects and centers the node. */
export function GraphTopNodes({
  graph,
  topNodes,
  selectedNodeId,
  onSelectNode,
}: GraphTopNodesProps) {
  const nodeById = useMemo(() => {
    const map = new Map(graph.nodes.map((node) => [node.id, node]));
    return map;
  }, [graph]);

  return (
    <section
      className={styles["cg-graph-panel"]}
      aria-labelledby="cg-graph-top-title"
    >
      <h3 id="cg-graph-top-title" className={styles["cg-graph-panel__title"]}>
        Top attention nodes
      </h3>
      <p className={styles["cg-graph-panel__hint"]}>
        Select a node to highlight it in the graph and open its details.
      </p>
      <ol className={styles["cg-graph-top"]}>
        {topNodes.map((entry, index) => {
          const node = nodeById.get(entry.nodeId);
          if (!node) {
            return null;
          }
          const isSelected = selectedNodeId === node.id;
          return (
            <li key={entry.nodeId}>
              <button
                type="button"
                className={styles["cg-graph-top__item"]}
                aria-pressed={isSelected}
                onClick={() => onSelectNode(node.id)}
              >
                <span className={styles["cg-graph-top__row"]}>
                  <span className={styles["cg-graph-top__rank"]}>
                    #{index + 1}
                  </span>
                  <span className={styles["cg-graph-top__weight"]}>
                    {formatAttention(entry.attention)}
                  </span>
                </span>
                <span className={styles["cg-graph-top__text"]}>
                  {truncateNodeText(node.text, 60)}
                </span>
                <span className={styles["cg-graph-top__meta"]}>
                  {NODE_KIND_LABELS[node.kind]} ·{" "}
                  {formatLineRange(node.start_line, node.end_line)} · {node.id}
                </span>
              </button>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
