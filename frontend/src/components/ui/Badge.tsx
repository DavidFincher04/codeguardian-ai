import { forwardRef, type CSSProperties, type HTMLAttributes } from "react";

import { cx } from "@/lib/cx";

export type BadgeTone =
  | "neutral"
  | "accent"
  | "success"
  | "warning"
  | "danger"
  | "info";

export type BadgeSize = "sm" | "md";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: BadgeTone;
  size?: BadgeSize;
  /** Shows a small leading dot. */
  dot?: boolean;
  /** Optional explicit dot colour (e.g. from a semantic colour helper). */
  dotColor?: string;
}

export const Badge = forwardRef<HTMLSpanElement, BadgeProps>(function Badge(
  {
    tone = "neutral",
    size = "md",
    dot = false,
    dotColor,
    className,
    children,
    ...rest
  },
  ref,
) {
  const dotStyle = dotColor
    ? ({ backgroundColor: dotColor } as CSSProperties)
    : undefined;
  return (
    <span
      ref={ref}
      className={cx("cg-badge", `cg-badge--${tone}`, `cg-badge--${size}`, className)}
      {...rest}
    >
      {dot && (
        <span
          className="cg-badge__dot"
          style={dotStyle}
          aria-hidden="true"
        />
      )}
      {children}
    </span>
  );
});
