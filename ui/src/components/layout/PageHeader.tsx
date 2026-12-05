import type { ReactNode } from "react";
import { CalendarDays, Clock3, WifiOff } from "lucide-react";
import { useClock } from "../../hooks/useClock";
import { formatTime, formatWeekdayDate } from "../../utils/format";

export function PageHeader({
  eyebrow,
  title,
  subtitle,
  meta,
  fromMock = false,
}: {
  eyebrow?: string;
  title: string;
  subtitle: string;
  meta?: ReactNode;
  fromMock?: boolean;
}) {
  const now = useClock(30_000);
  return (
    <header className="page-header">
      <div className="page-header-copy">
        {eyebrow && <p className="eyebrow">{eyebrow}</p>}
        <h1>{title}</h1>
        <p className="page-subtitle">{subtitle}</p>
      </div>
      <div className="page-header-side">
        <div className="page-datetime">
          <span className="datetime-icon" aria-hidden="true">
            <CalendarDays size={18} />
          </span>
          <div>
            <span>{formatWeekdayDate(now)}</span>
            <strong>
              <Clock3 size={13} aria-hidden="true" />
              {formatTime(now)}
            </strong>
          </div>
        </div>
        {fromMock && (
          <span className="demo-pill" title="The API is unavailable; showing deterministic demo data.">
            <WifiOff size={13} aria-hidden="true" />
            Demo data
          </span>
        )}
        {meta && <div className="page-header-meta">{meta}</div>}
      </div>
    </header>
  );
}
