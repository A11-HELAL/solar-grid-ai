export function PageSkeleton({ label, kpis = 4, charts = 2 }: { label: string; kpis?: number; charts?: number }) {
  return (
    <div className="page-skeleton" role="status" aria-live="polite">
      <span className="sr-only">{label}</span>
      <div className="skeleton-kpis">
        {Array.from({ length: kpis }, (_, index) => (
          <div className="skeleton-card" key={`kpi-${index}`}>
            <span className="skeleton-block skeleton-icon" />
            <span className="skeleton-block skeleton-label" />
            <span className="skeleton-block skeleton-value" />
            <span className="skeleton-block skeleton-line" />
          </div>
        ))}
      </div>
      <div className={`skeleton-charts count-${charts}`}>
        {Array.from({ length: charts }, (_, index) => (
          <div className="skeleton-card skeleton-chart" key={`chart-${index}`}>
            <span className="skeleton-block skeleton-label" />
            <span className="skeleton-block skeleton-graph" />
          </div>
        ))}
      </div>
    </div>
  );
}
