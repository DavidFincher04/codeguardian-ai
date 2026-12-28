import { forwardRef, type HTMLAttributes } from "react";

import { cx } from "@/lib/cx";

export type SpinnerSize = "sm" | "md" | "lg";

export interface SpinnerProps extends HTMLAttributes<HTMLSpanElement> {
  size?: SpinnerSize;
  /** Accessible status text; visually hidden. Defaults to "Loading". */
  label?: string;
}

export const Spinner = forwardRef<HTMLSpanElement, SpinnerProps>(
  function Spinner(
    { size = "md", label = "Loading", className, ...rest },
    ref,
  ) {
    return (
      <span
        ref={ref}
        className={cx("cg-spinner", `cg-spinner--${size}`, className)}
        role="status"
        aria-live="polite"
        aria-label={label}
        {...rest}
      >
        <span className="cg-spinner__ring" aria-hidden="true" />
        <span className="cg-visually-hidden">{label}</span>
      </span>
    );
  },
);
