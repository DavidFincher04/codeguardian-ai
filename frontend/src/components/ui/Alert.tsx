import { forwardRef, type HTMLAttributes, type ReactNode } from "react";

import { cx } from "@/lib/cx";

export type AlertVariant = "info" | "success" | "warning" | "error";

export interface AlertProps
  extends Omit<HTMLAttributes<HTMLDivElement>, "title"> {
  variant?: AlertVariant;
  title?: ReactNode;
  children?: ReactNode;
  onDismiss?: () => void;
  dismissLabel?: string;
}

const ICONS: Record<AlertVariant, string> = {
  info: "i",
  success: "\u2713",
  warning: "!",
  error: "\u00d7",
};

export const Alert = forwardRef<HTMLDivElement, AlertProps>(function Alert(
  {
    variant = "info",
    title,
    children,
    onDismiss,
    dismissLabel = "Dismiss",
    role,
    className,
    ...rest
  },
  ref,
) {
  const defaultRole = variant === "error" || variant === "warning" ? "alert" : "status";
  return (
    <div
      ref={ref}
      role={role ?? defaultRole}
      className={cx("cg-alert", `cg-alert--${variant}`, className)}
      {...rest}
    >
      <span className="cg-alert__icon" aria-hidden="true">
        {ICONS[variant]}
      </span>
      <div className="cg-alert__content">
        {title && <p className="cg-alert__title">{title}</p>}
        {children && <div className="cg-alert__body">{children}</div>}
      </div>
      {onDismiss && (
        <button
          type="button"
          className="cg-alert__dismiss"
          onClick={onDismiss}
          aria-label={dismissLabel}
        >
          <span aria-hidden="true">{"\u00d7"}</span>
        </button>
      )}
    </div>
  );
});
