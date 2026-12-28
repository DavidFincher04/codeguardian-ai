import { forwardRef, type HTMLAttributes } from "react";

import { cx } from "@/lib/cx";

export type CardVariant = "default" | "outlined" | "subtle";
export type CardPadding = "none" | "sm" | "md" | "lg";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: CardVariant;
  padding?: CardPadding;
}

export const Card = forwardRef<HTMLDivElement, CardProps>(function Card(
  { variant = "default", padding = "md", className, ...rest },
  ref,
) {
  return (
    <div
      ref={ref}
      className={cx(
        "cg-card",
        `cg-card--${variant}`,
        `cg-card--padding-${padding}`,
        className,
      )}
      {...rest}
    />
  );
});
