import { AlertTriangle } from "lucide-react";

export function ErrorState({ message, compact = false }: { message: string; compact?: boolean }) {
  return (
    <div className={`state-box state-error ${compact ? "is-compact" : ""}`} role="alert">
      <AlertTriangle size={19} aria-hidden="true" />
      <span>
        <strong>Data request failed.</strong> {message}
      </span>
    </div>
  );
}
