import type { ReactNode } from "react";

import { cx } from "@/lib/cx";

export interface EmptyStateProps {
  title: string;
  description?: ReactNode;
  icon?: ReactNode;
  action?: ReactNode;
  headingLevel?: 2 | 3 | 4;
  className?: string;
}

export function EmptyState({
  title,
  description,
  icon,
  action,
  headingLevel = 2,
  className,
}: EmptyStateProps) {
  const Heading = `h${headingLevel}` as "h2" | "h3" | "h4";
  return (
    <div className={cx("cg-empty-state", className)}>
      {icon && (
        <div className="cg-empty-state__icon" aria-hidden="true">
          {icon}
        </div>
      )}
      <Heading className="cg-empty-state__title">{title}</Heading>
      {description && (
        <p className="cg-empty-state__description">{description}</p>
      )}
      {action && <div className="cg-empty-state__action">{action}</div>}
    </div>
  );
}
