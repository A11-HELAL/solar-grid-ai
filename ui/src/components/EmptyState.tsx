import { Inbox } from "lucide-react";

export function EmptyState({ message, compact = false }: { message: string; compact?: boolean }) {
  return (
    <div className={`state-box ${compact ? "is-compact" : ""}`}>
      <Inbox size={20} aria-hidden="true" />
      <span>{message}</span>
    </div>
  );
}
