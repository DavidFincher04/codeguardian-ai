import type { ReactNode } from "react";

import { cx } from "@/lib/cx";

export interface PageHeaderProps {
  title: string;
  description?: ReactNode;
  eyebrow?: ReactNode;
  actions?: ReactNode;
  meta?: ReactNode;
  className?: string;
}

export function PageHeader({
  title,
  description,
  eyebrow,
  actions,
  meta,
  className,
}: PageHeaderProps) {
  return (
    <header className={cx("cg-page-header", className)}>
      <div className="cg-page-header__main">
        {eyebrow && <div className="cg-page-header__eyebrow">{eyebrow}</div>}
        <h1 className="cg-page-header__title">{title}</h1>
        {description && (
          <p className="cg-page-header__description">{description}</p>
        )}
        {meta && <div className="cg-page-header__meta">{meta}</div>}
      </div>
      {actions && <div className="cg-page-header__actions">{actions}</div>}
    </header>
  );
}
