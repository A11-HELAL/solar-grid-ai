import type { CSSProperties } from "react";
import { STATUS_COLORS, STATUS_LABELS } from "../constants";

export function StatusBadge({ status, dot = true, className = "" }: { status: string; dot?: boolean; className?: string }) {
  const key = status.toUpperCase();
  const color = STATUS_COLORS[key] ?? "var(--text-muted)";
  return (
    <span
      className={`badge status-badge ${className}`}
      style={{ "--badge-color": color } as CSSProperties}
      aria-label={`Status: ${status}`}
    >
      {dot && <span className="badge-indicator" aria-hidden="true" />}
      {STATUS_LABELS[key] ?? status}
    </span>
  );
}
