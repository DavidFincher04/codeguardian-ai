import type { HTMLAttributes } from "react";

import type { Confidence } from "@/lib/api/types";
import { cx } from "@/lib/cx";

import { Badge, type BadgeSize } from "./Badge";

export interface ConfidenceBadgeProps
  extends Omit<HTMLAttributes<HTMLSpanElement>, "children"> {
  confidence: Confidence | null | undefined;
  label?: string;
  size?: BadgeSize;
  showDot?: boolean;
}

const LABELS: Record<Confidence, string> = {
  high: "High confidence",
  medium: "Medium confidence",
  low: "Low confidence",
};

export function ConfidenceBadge({
  confidence,
  label,
  size = "md",
  showDot = false,
  className,
  ...rest
}: ConfidenceBadgeProps) {
  const key = confidence ?? "unrated";
  return (
    <Badge
      size={size}
      dot={showDot}
      className={cx("cg-badge--semantic", `cg-badge--confidence-${key}`, className)}
      {...rest}
    >
      {label ?? (confidence ? LABELS[confidence] : "Unrated")}
    </Badge>
  );
}
