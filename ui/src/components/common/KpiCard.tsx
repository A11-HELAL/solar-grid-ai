import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { ArrowDownRight, ArrowUpRight } from "lucide-react";
import { Sparkline } from "./Primitives";

export type AccentName = "green" | "blue" | "yellow" | "purple" | "red";

interface KpiCardProps {
  title: string;
  value: string;
  icon: LucideIcon;
  accent?: AccentName;
  detail?: string;
  delta?: string;
  deltaTone?: "positive" | "negative" | "neutral";
  sparkline?: number[];
  sparkColor?: string;
  footer?: ReactNode;
  className?: string;
  valueSize?: "default" | "small";
}

export function KpiCard({
  title,
  value,
  icon: Icon,
  accent = "green",
  detail,
  delta,
  deltaTone,
  sparkline,
  sparkColor,
  footer,
  className = "",
  valueSize = "default",
}: KpiCardProps) {
  const negative = delta?.trim().startsWith("-");
  const resolvedTone = deltaTone ?? (negative ? "negative" : "positive");
  const DeltaIcon = negative ? ArrowDownRight : ArrowUpRight;

  return (
    <article className={`kpi-card accent-${accent} ${className}`}>
      <div className="kpi-card-top">
        <span className="kpi-icon" aria-hidden="true">
          <Icon size={21} strokeWidth={2.1} />
        </span>
        {delta && (
          <span className={`kpi-delta is-${resolvedTone}`}>
            <DeltaIcon size={13} aria-hidden="true" />
            {delta}
          </span>
        )}
      </div>
      <p className="kpi-label">{title}</p>
      <p className={`kpi-value ${valueSize === "small" ? "is-small" : ""}`}>{value}</p>
      {detail && <p className="kpi-detail">{detail}</p>}
      {sparkline && sparkline.length > 1 && (
        <div className="kpi-sparkline">
          <Sparkline data={sparkline} color={sparkColor ?? "var(--green)"} />
        </div>
      )}
      {footer && <div className="kpi-footer">{footer}</div>}
    </article>
  );
}
