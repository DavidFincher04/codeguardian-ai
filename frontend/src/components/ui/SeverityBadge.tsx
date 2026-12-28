import type { HTMLAttributes } from "react";

import type { Severity } from "@/lib/api/types";
import { cx } from "@/lib/cx";

import { Badge, type BadgeSize } from "./Badge";

export interface SeverityBadgeProps
  extends Omit<HTMLAttributes<HTMLSpanElement>, "children"> {
  severity: Severity;
  label?: string;
  size?: BadgeSize;
  showDot?: boolean;
}

const LABELS: Record<Severity, string> = {
  critical: "Critical",
  high: "High",
  medium: "Medium",
  low: "Low",
  info: "Info",
};

export function SeverityBadge({
  severity,
  label,
  size = "md",
  showDot = true,
  className,
  ...rest
}: SeverityBadgeProps) {
  return (
    <Badge
      size={size}
      dot={showDot}
      className={cx("cg-badge--semantic", `cg-badge--severity-${severity}`, className)}
      {...rest}
    >
      {label ?? LABELS[severity]}
    </Badge>
  );
}
