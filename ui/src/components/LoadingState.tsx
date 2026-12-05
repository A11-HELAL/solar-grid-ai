export function LoadingState({ label = "Loading data…", compact = false }: { label?: string; compact?: boolean }) {
  return (
    <div className={`state-box ${compact ? "is-compact" : ""}`} role="status" aria-live="polite">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}
