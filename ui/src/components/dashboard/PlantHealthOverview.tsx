import { Droplets, ShieldCheck } from "lucide-react";
import type { SoilingResponse } from "../../api/types";
import { SOILING_THRESHOLD_PCT } from "../../constants";
import { formatNumber, formatPercent, formatShortDate } from "../../utils/format";

export function PlantHealthOverview({ soiling }: { soiling: SoilingResponse }) {
  const latest = soiling[soiling.length - 1];
  const previous = soiling[soiling.length - 2];
  const loss = latest?.soiling_loss_pct ?? 0;
  const change = latest && previous ? latest.soiling_loss_pct - previous.soiling_loss_pct : 0;
  const recoveryCount = soiling.filter((r) => r.is_recovery_event).length;
  const threshold = SOILING_THRESHOLD_PCT;
  const pct = Math.min(100, (loss / threshold) * 100);
  const status = loss >= threshold ? "Cleaning recommended" : "Operating within limits";

  return (
    <section className="surface health-overview" aria-label="Plant health overview">
      <div className="card-heading">
        <div><h2>Plant Health Overview</h2><p>30-day soiling and performance trend</p></div>
        <span className={`health-pill ${loss >= threshold ? "is-warning" : "is-good"}`}>
          <ShieldCheck size={13} aria-hidden="true" /> {status}
        </span>
      </div>
      <div className="health-overview-grid">
        <div className="health-gauge">
          <div className="health-gauge-head">
            <span className="metric-icon is-yellow"><Droplets size={17} /></span>
            <div><small>Soiling loss</small><strong>{formatPercent(loss)}</strong></div>
          </div>
          <div className="threshold-track" role="img" aria-label={`Soiling ${formatPercent(loss)} of ${formatPercent(threshold)} threshold`}>
            <span className="threshold-fill" style={{ width: `${pct}%` }} />
            <span className="threshold-marker" style={{ left: "100%" }} aria-hidden="true" />
          </div>
          <div className="threshold-labels"><span>0%</span><span>Cleaning threshold {formatPercent(threshold)}</span></div>
        </div>
        <div className="health-stats">
          <div><small>24h change</small><strong className={change <= 0 ? "text-green" : "text-yellow"}>{change > 0 ? "+" : ""}{formatNumber(change)} pts</strong></div>
          <div><small>Recovery events</small><strong>{recoveryCount}</strong></div>
          <div><small>Last observation</small><strong>{formatShortDate(latest?.date_utc)}</strong></div>
        </div>
      </div>
    </section>
  );
}
