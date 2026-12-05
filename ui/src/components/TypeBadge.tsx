import type { CSSProperties } from "react";
import { AlertTriangle, CloudRain, Droplets, Waves } from "lucide-react";
import { ALERT_TYPE_COLORS, ALERT_TYPE_LABELS } from "../constants";

const TYPE_ICONS = { SOILING: Droplets, FAULT: AlertTriangle, CLIPPING: Waves };

export function TypeBadge({ type }: { type: string }) {
  const key = type.toUpperCase();
  const Icon = TYPE_ICONS[key as keyof typeof TYPE_ICONS] ?? CloudRain;
  const color = ALERT_TYPE_COLORS[key] ?? "var(--text-muted)";
  return (
    <span className="type-badge" style={{ "--type-color": color } as CSSProperties}>
      <Icon size={13} aria-hidden="true" />
      {ALERT_TYPE_LABELS[key] ?? type}
    </span>
  );
}
