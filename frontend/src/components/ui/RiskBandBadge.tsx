import type { HTMLAttributes } from "react";

import type { RiskBand } from "@/lib/api/types";
import { cx } from "@/lib/cx";

import { Badge, type BadgeSize } from "./Badge";

export interface RiskBandBadgeProps
  extends Omit<HTMLAttributes<HTMLSpanElement>, "children"> {
  /** Null means the function was not scored or has no usable evidence. */
  band: RiskBand | null;
  label?: string;
  /** Optional 0–1 risk probability, shown as a rounded percentage. */
  probability?: number | null;
  size?: BadgeSize;
  showDot?: boolean;
}

/**
 * Band labels are deliberately explicit that the bundled model is a demo
 * signal: on its held-out test split cag-gnn-v1 performs near random.
 */
const LABELS: Record<RiskBand, string> = {
  low: "Low risk",
  medium: "Medium risk",
  high: "High (demo)",
};

export const INSUFFICIENT_EVIDENCE_LABEL = "Insufficient evidence";

export function RiskBandBadge({
  band,
  label,
  probability,
  size = "md",
  showDot = true,
  className,
  ...rest
}: RiskBandBadgeProps) {
  if (band === null) {
    return (
      <Badge
        size={size}
        dot={false}
        className={cx("cg-badge--semantic", "cg-badge--risk-insufficient", className)}
        {...rest}
      >
        {label ?? INSUFFICIENT_EVIDENCE_LABEL}
      </Badge>
    );
  }
  const base = label ?? LABELS[band];
  const text =
    probability !== null && probability !== undefined
      ? `${base} \u00b7 ${Math.round(probability * 100)}%`
      : base;
  return (
    <Badge
      size={size}
      dot={showDot}
      className={cx("cg-badge--semantic", `cg-badge--risk-${band}`, className)}
      {...rest}
    >
      {text}
    </Badge>
  );
}
