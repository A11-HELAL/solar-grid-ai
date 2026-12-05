import type { ReactNode } from "react";

export function ChartCard({
  title,
  description,
  children,
  chartLabel,
  className = "",
  action,
  footer,
}: {
  title: string;
  description?: string;
  children: ReactNode;
  chartLabel: string;
  className?: string;
  action?: ReactNode;
  footer?: ReactNode;
}) {
  return (
    <section className={`surface chart-card ${className}`} aria-label={chartLabel}>
      <div className="card-heading">
        <div>
          <h2>{title}</h2>
          {description && <p>{description}</p>}
        </div>
        {action && <div className="card-action">{action}</div>}
      </div>
      {children}
      {footer && <div className="card-footer">{footer}</div>}
    </section>
  );
}
