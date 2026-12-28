import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

import { cx } from "@/lib/cx";

export type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";
export type ButtonSize = "sm" | "md" | "lg";

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: ButtonSize;
  /** Disables the button and shows an inline spinner. Alias: `loading`. */
  isLoading?: boolean;
  /** Alias for `isLoading`. */
  loading?: boolean;
  fullWidth?: boolean;
  leftIcon?: ReactNode;
  rightIcon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  function Button(
    {
      variant = "primary",
      size = "md",
      isLoading = false,
      loading,
      fullWidth = false,
      leftIcon,
      rightIcon,
      disabled,
      type = "button",
      className,
      children,
      ...rest
    },
    ref,
  ) {
    const busy = Boolean(isLoading || loading);
    return (
      <button
        ref={ref}
        type={type}
        className={cx(
          "cg-btn",
          `cg-btn--${variant}`,
          `cg-btn--${size}`,
          fullWidth && "cg-btn--full",
          className,
        )}
        disabled={disabled || busy}
        aria-busy={busy || undefined}
        {...rest}
      >
        {busy ? (
          <span className="cg-btn__spinner" aria-hidden="true" />
        ) : (
          leftIcon && (
            <span className="cg-btn__icon" aria-hidden="true">
              {leftIcon}
            </span>
          )
        )}
        <span className="cg-btn__label">{children}</span>
        {!busy && rightIcon && (
          <span className="cg-btn__icon" aria-hidden="true">
            {rightIcon}
          </span>
        )}
      </button>
    );
  },
);
