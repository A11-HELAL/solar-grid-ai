import { Activity, Gauge, Sun, Thermometer } from "lucide-react";
import type { PlantSummaryResponse } from "../../api/types";
import { StatusBadge } from "../StatusBadge";
import { CircularProgress } from "../common/CircularProgress";
import { formatDateTime, formatNumber, formatPercent, ratioToPercent } from "../../utils/format";

export function PlantStatusCard({ summary, loading = false }: { summary: PlantSummaryResponse; loading?: boolean }) {
  const operational = summary.operational_pct ?? 98.7;
  const pr = ratioToPercent(summary.current_pr_tc) ?? summary.efficiency_pr_pct;
  return (
    <section className="surface status-card" aria-label="Plant status">
      <div className="card-heading">
        <div>
          <h2>Plant Status</h2>
          <p>Live operational snapshot</p>
        </div>
        <StatusBadge status={summary.status ?? "ONLINE"} />
      </div>
      <div className="status-card-body">
        <CircularProgress value={operational} label="Plant operational availability">
          <strong>{formatPercent(operational)}</strong>
          <span>Operational</span>
        </CircularProgress>
        <div className="status-metrics">
          <div>
            <span className="metric-icon"><Sun size={16} aria-hidden="true" /></span>
            <div><small>Irradiance</small><strong>{formatNumber(summary.avg_irradiance_wm2)} W/m²</strong></div>
          </div>
          <div>
            <span className="metric-icon"><Thermometer size={16} aria-hidden="true" /></span>
            <div><small>Module temp</small><strong>{formatNumber(summary.avg_temp_c)} °C</strong></div>
          </div>
          <div>
            <span className="metric-icon"><Gauge size={16} aria-hidden="true" /></span>
            <div><small>Corrected PR</small><strong>{formatPercent(pr)}</strong></div>
          </div>
        </div>
      </div>
      <div className="status-card-foot">
        <Activity size={14} aria-hidden="true" />
        <span>{loading ? "Syncing live telemetry…" : `Last updated ${formatDateTime(summary.updated_at_utc)}`}</span>
      </div>
    </section>
  );
}
