import {
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { SoilingRecord } from "../../api/types";
import { SOILING_THRESHOLD_PCT } from "../../constants";
import { ChartCard } from "../ChartCard";
import { EmptyState } from "../EmptyState";
import { LoadingState } from "../LoadingState";
import { formatPercent, formatRatioPercent, formatShortDate } from "../../utils/format";

function TooltipContent({ active, payload }: { active?: boolean; payload?: Array<{ payload?: SoilingRecord & { prPct?: number; prSmoothPct?: number; recoveryY?: number } }> }) {
  const p = payload?.[0]?.payload;
  if (!active || !p) return null;
  return (
    <div className="chart-tooltip">
      <div className="tooltip-title"><span>{formatShortDate(p.date_utc)}</span><small>{p.status ?? "—"}</small></div>
      <div className="tooltip-row"><span><i className="tooltip-dot is-green" />Corrected PR</span><strong>{formatRatioPercent(p.pr_tc)}</strong></div>
      <div className="tooltip-row"><span><i className="tooltip-dot is-yellow" />Soiling loss</span><strong>{formatPercent(p.soiling_loss_pct)}</strong></div>
      {p.is_recovery_event && <div className="tooltip-row"><span><i className="tooltip-dot is-blue" />Recovery</span><strong>Event</strong></div>}
    </div>
  );
}

export function SoilingTrendChart({ records, loading = false }: { records: SoilingRecord[]; loading?: boolean }) {
  const data = records.map((r) => ({
    ...r,
    prPct: r.pr_tc !== undefined ? r.pr_tc * 100 : undefined,
    prSmoothPct: r.pr_smooth !== undefined ? r.pr_smooth * 100 : undefined,
    recoveryY: r.is_recovery_event ? (r.pr_tc !== undefined ? r.pr_tc * 100 : undefined) : undefined,
  }));

  return (
    <ChartCard
      title="30-Day PR & Soiling Trend"
      description="Temperature-corrected performance ratio with soiling loss and recovery events"
      chartLabel="30 day performance ratio and soiling trend"
      footer={
        <div className="chart-legend">
          <span><i className="legend-line is-green" />Corrected PR</span>
          <span><i className="legend-line is-yellow" />Soiling loss</span>
          <span><i className="legend-line is-yellow is-dashed" />5% threshold</span>
          <span><i className="legend-line is-blue" />Recovery event</span>
        </div>
      }
    >
      {loading && !data.length ? <LoadingState label="Loading soiling history…" /> : !data.length ? <EmptyState message="No soiling history available." /> : (
        <div className="chart-container soiling-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 14, right: 18, bottom: 4, left: 0 }}>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 6" vertical={false} />
              <XAxis dataKey="date_utc" tickFormatter={(v) => formatShortDate(String(v))} tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={{ stroke: "var(--border)" }} tickLine={false} minTickGap={24} />
              <YAxis yAxisId="pr" domain={["dataMin - 2", "dataMax + 1"]} tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={false} tickLine={false} width={42} tickFormatter={(v) => `${Number(v).toFixed(0)}%`} label={{ value: "PR (%)", angle: -90, position: "insideLeft", offset: 8, fill: "var(--text-muted)", fontSize: 11 }} />
              <YAxis yAxisId="soil" orientation="right" domain={[0, 10]} tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={false} tickLine={false} width={42} tickFormatter={(v) => `${v}%`} label={{ value: "Soiling (%)", angle: 90, position: "insideRight", offset: 8, fill: "var(--text-muted)", fontSize: 11 }} />
              <Tooltip content={<TooltipContent />} />
              <ReferenceLine yAxisId="soil" y={SOILING_THRESHOLD_PCT} stroke="#F5C542" strokeDasharray="6 6" />
              <Line yAxisId="pr" type="monotone" dataKey="prPct" name="Corrected PR" stroke="#36E6A0" strokeWidth={2.6} dot={false} activeDot={{ r: 4 }} />
              <Line yAxisId="soil" type="monotone" dataKey="soiling_loss_pct" name="Soiling loss" stroke="#F5C542" strokeWidth={2.2} dot={false} activeDot={{ r: 4 }} />
              <Scatter yAxisId="pr" dataKey="recoveryY" name="Recovery event" fill="#3995FF" />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
