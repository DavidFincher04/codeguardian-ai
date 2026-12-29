import { nodeKindColor } from "@/lib/colors";
import { cx } from "@/lib/cx";
import type { NodeKind } from "@/lib/api";

import { NODE_KINDS, NODE_KIND_LABELS } from "./constants";
import styles from "./graph.module.css";

/** CSS shape swatch per node kind (kept in sync with the Cytoscape shapes). */
const LEGEND_SHAPE_CLASSES: Record<NodeKind, string> = {
  entry: styles["cg-graph-legend__shape--ellipse"],
  exit: styles["cg-graph-legend__shape--octagon"],
  declaration: styles["cg-graph-legend__shape--round-rectangle"],
  assignment: styles["cg-graph-legend__shape--round-rectangle"],
  call: styles["cg-graph-legend__shape--hexagon"],
  if: styles["cg-graph-legend__shape--diamond"],
  loop: styles["cg-graph-legend__shape--parallelogram"],
  switch: styles["cg-graph-legend__shape--hexagon"],
  return: styles["cg-graph-legend__shape--tag"],
  jump: styles["cg-graph-legend__shape--tag"],
  "block-other": styles["cg-graph-legend__shape--round-rectangle"],
  "expression-other": styles["cg-graph-legend__shape--parallelogram"],
};

/** Node-kind legend; entry/exit are labelled as synthetic. */
export function GraphLegend() {
  return (
    <section
      className={styles["cg-graph-panel"]}
      aria-labelledby="cg-graph-legend-title"
    >
      <h3 id="cg-graph-legend-title" className={styles["cg-graph-panel__title"]}>
        Node kinds
      </h3>
      <ul className={styles["cg-graph-legend"]}>
        {NODE_KINDS.map((kind) => {
          const color = nodeKindColor(kind);
          return (
            <li key={kind} className={styles["cg-graph-legend__item"]}>
              <span
                className={cx(
                  styles["cg-graph-legend__shape"],
                  LEGEND_SHAPE_CLASSES[kind],
                )}
                style={{ borderColor: color, backgroundColor: `${color}22` }}
                aria-hidden="true"
              />
              <span className={styles["cg-graph-legend__text"]}>
                {NODE_KIND_LABELS[kind]}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
