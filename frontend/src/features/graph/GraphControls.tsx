import { edgeTypeColor } from "@/lib/colors";
import { cx } from "@/lib/cx";
import type { CagGraph, EdgeType } from "@/lib/api";

import {
  DASHED_EDGE_TYPES,
  EDGE_TYPES,
  EDGE_TYPE_DESCRIPTIONS,
  EDGE_TYPE_LABELS,
} from "./constants";
import type { EdgeTypeVisibility } from "./graphModel";
import styles from "./graph.module.css";

export interface GraphControlsProps {
  graph: CagGraph;
  visibility: EdgeTypeVisibility;
  onToggleEdgeType: (type: EdgeType) => void;
  isLite: boolean;
  attentionAvailable: boolean;
  attentionFocus: boolean;
  attentionHint: string;
  onToggleAttentionFocus: () => void;
}

/**
 * Edge-type toggles (all six types) and the Attention focus toggle.
 * In lite mode the `data` toggle is disabled and labelled "not in lite mode".
 */
export function GraphControls({
  graph,
  visibility,
  onToggleEdgeType,
  isLite,
  attentionAvailable,
  attentionFocus,
  attentionHint,
  onToggleAttentionFocus,
}: GraphControlsProps) {
  const edgeCounts = graph.stats.edge_counts;

  return (
    <div className={styles["cg-graph-controls"]}>
      <div
        className={styles["cg-graph-controls__group"]}
        role="group"
        aria-label="Edge type filters"
      >
        <span className={styles["cg-graph-controls__label"]}>Edges</span>
        {EDGE_TYPES.map((type) => {
          const liteDisabled = type === "data" && isLite;
          const checked = liteDisabled ? false : visibility[type];
          const count = liteDisabled ? 0 : (edgeCounts[type] ?? 0);
          return (
            <label
              key={type}
              className={cx(
                styles["cg-graph-toggle"],
                liteDisabled && styles["cg-graph-toggle--disabled"],
              )}
              title={EDGE_TYPE_DESCRIPTIONS[type]}
            >
              <input
                type="checkbox"
                checked={checked}
                disabled={liteDisabled}
                onChange={() => onToggleEdgeType(type)}
                aria-label={
                  liteDisabled
                    ? `${EDGE_TYPE_LABELS[type]} edges — not in lite mode`
                    : `${EDGE_TYPE_LABELS[type]} edges (${count})`
                }
              />
              <span
                className={cx(
                  styles["cg-graph-toggle__swatch"],
                  DASHED_EDGE_TYPES.has(type) &&
                    styles["cg-graph-toggle__swatch--dashed"],
                )}
                style={{ borderTopColor: edgeTypeColor(type) }}
                aria-hidden="true"
              />
              <span>{EDGE_TYPE_LABELS[type]}</span>
              <span className={styles["cg-graph-toggle__count"]}>
                {liteDisabled ? "not in lite mode" : count}
              </span>
            </label>
          );
        })}
      </div>

      <div className={styles["cg-graph-controls__group"]}>
        <button
          type="button"
          className={styles["cg-graph-focus-button"]}
          aria-pressed={attentionAvailable && attentionFocus}
          disabled={!attentionAvailable}
          onClick={onToggleAttentionFocus}
        >
          Attention focus
        </button>
      </div>

      <p className={styles["cg-graph-controls__hint"]}>{attentionHint}</p>
    </div>
  );
}
