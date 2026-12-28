import type { HTMLAttributes } from "react";

import type { RiskBand } from "@/lib/api/types";
import { cx } from "@/lib/cx";

import { Badge, type BadgeSize } from "./Badge";

export interface RiskBandBadgeProps
  extends Omit<HTMLAttributes<HTMLSpanElement>, "children"> {
  band: RiskBand;
  label?: string;
  /** Optional 0–1 risk probability, shown as a rounded percentage. */
  probability?: number | null;
  size?: BadgeSize;
  showDot?: boolean;
}

const LABELS: Record<RiskBand, string> = {
  low: "Low risk",
  medium: "Medium risk",
  high: "High risk",
};

export function RiskBandBadge({
  band,
  label,
  probability,
  size = "md",
  showDot = true,
  className,
  ...rest
}: RiskBandBadgeProps) {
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
