import type { ReactNode } from "react";

import { ApiError } from "@/lib/api/client";
import { cx } from "@/lib/cx";

import { Button } from "./Button";

export interface ErrorStateProps {
  title?: string;
  message?: ReactNode;
  /** An `ApiError`, `Error`, string or unknown value to derive a message from. */
  error?: unknown;
  onRetry?: () => void;
  retryLabel?: string;
  className?: string;
}

function describeError(error: unknown): {
  message: string;
  code: string | null;
} {
  if (error instanceof ApiError) {
    return { message: error.message, code: error.code };
  }
  if (error instanceof Error) {
    return { message: error.message, code: null };
  }
  if (typeof error === "string" && error.trim() !== "") {
    return { message: error, code: null };
  }
  return { message: "An unexpected error occurred.", code: null };
}

export function ErrorState({
  title = "Something went wrong",
  message,
  error,
  onRetry,
  retryLabel = "Try again",
  className,
}: ErrorStateProps) {
  const described = error !== undefined ? describeError(error) : null;
  const body = message ?? described?.message ?? "An unexpected error occurred.";
  return (
    <div className={cx("cg-error-state", className)} role="alert">
      <div className="cg-error-state__icon" aria-hidden="true">
        !
      </div>
      <h2 className="cg-error-state__title">{title}</h2>
      <p className="cg-error-state__message">{body}</p>
      {described?.code && (
        <p className="cg-error-state__code">
          Error code: <code>{described.code}</code>
        </p>
      )}
      {onRetry && (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
    </div>
  );
}
