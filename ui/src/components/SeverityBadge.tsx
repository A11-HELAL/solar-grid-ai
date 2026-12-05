import type { CSSProperties } from "react";
import { SEVERITY_COLORS, SEVERITY_LABELS } from "../constants";

export function SeverityBadge({ severity }: { severity: string }) {
  const key = severity.toUpperCase();
  const color = SEVERITY_COLORS[key] ?? "var(--text-muted)";
  return (
    <span
      className="badge severity-badge"
      style={{ "--badge-color": color } as CSSProperties}
      aria-label={`Severity: ${severity}`}
    >
      <span className="badge-indicator" aria-hidden="true" />
      {SEVERITY_LABELS[key] ?? severity}
    </span>
  );
}
