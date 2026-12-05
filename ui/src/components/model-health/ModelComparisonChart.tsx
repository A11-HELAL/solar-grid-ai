import { Bar, CartesianGrid, ComposedChart, Legend, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ModelMetric } from "../../api/types";
import { MODEL_COLORS } from "../../constants";
import { ChartCard } from "../ChartCard";
import { EmptyState } from "../EmptyState";
import { LoadingState } from "../LoadingState";

function TooltipContent({ active, payload, label }: { active?: boolean; payload?: Array<{ name?: string; value?: number; color?: string }>; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <div className="tooltip-title"><span>{label}</span><small>Model benchmark</small></div>
      {payload.map((entry) => (
        <div className="tooltip-row" key={entry.name}>
          <span><i className="tooltip-dot" style={{ color: entry.color }} />{entry.name}</span>
          <strong>{entry.name === "nMAE" ? `${Number(entry.value).toFixed(1)}%` : Number(entry.value).toFixed(2)}</strong>
        </div>
      ))}
    </div>
  );
}

export function ModelComparisonChart({ models, loading = false }: { models: ModelMetric[]; loading?: boolean }) {
  const data = models.map((m) => ({ ...m, fill: MODEL_COLORS[m.model_id] ?? "#3995FF" }));
  return (
    <ChartCard title="Ablation Study — Model Comparison" description="M0–M4 benchmark: nMAE (%) and RMSE (kW)" chartLabel="Model ablation comparison chart">
      {loading && !data.length ? <LoadingState label="Loading model metrics…" /> : !data.length ? <EmptyState message="No model metrics available." /> : (
        <div className="chart-container ablation-chart">
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 14, right: 20, bottom: 8, left: 0 }}>
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 6" vertical={false} />
              <XAxis dataKey="model_id" tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={{ stroke: "var(--border)" }} tickLine={false} />
              <YAxis yAxisId="nmae" tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={false} tickLine={false} width={44} tickFormatter={(v) => `${v}%`} label={{ value: "nMAE (%)", angle: -90, position: "insideLeft", offset: 8, fill: "var(--text-muted)", fontSize: 11 }} />
              <YAxis yAxisId="rmse" orientation="right" tick={{ fill: "var(--text-muted)", fontSize: 11 }} axisLine={false} tickLine={false} width={44} tickFormatter={(v) => `${v}`} label={{ value: "RMSE (kW)", angle: 90, position: "insideRight", offset: 8, fill: "var(--text-muted)", fontSize: 11 }} />
              <Tooltip content={<TooltipContent />} />
              <Legend wrapperStyle={{ fontSize: 11, color: "#94A3B8" }} />
              <Bar yAxisId="nmae" dataKey="nmae_pct" name="nMAE" radius={[6, 6, 0, 0]} fill="#36E6A0" />
              <Line yAxisId="rmse" type="monotone" dataKey="rmse_kw" name="RMSE" stroke="#A56BFF" strokeWidth={2.4} dot={{ r: 4, fill: "#A56BFF" }} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
