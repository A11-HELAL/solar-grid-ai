import { useState } from "react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CalendarRange } from "lucide-react";
import type { ForecastRecord, ForecastResponse } from "../../api/types";
import { ChartCard } from "../ChartCard";
import { EmptyState } from "../EmptyState";
import { LoadingState } from "../LoadingState";
import {
  formatHourLabel,
  formatHourValue,
  formatNumber,
  formatPower,
  powerUnit,
} from "../../utils/format";

function ForecastTooltip({
  active,
  payload,
  label,
}: {
  active?: boolean;
  payload?: Array<{ payload?: ForecastRecord }>;
  label?: string | number;
}) {
  const point = payload?.[0]?.payload;
  if (!active || !point) return null;
  const numericLabel = typeof label === "number" ? label : Number(label);
  return (
    <div className="chart-tooltip">
      <div className="tooltip-title">
        <span>{formatHourValue(numericLabel)} UTC</span>
        <small>{Number.isFinite(numericLabel) ? formatHourLabel(numericLabel) : ""}</small>
      </div>
      <div className="tooltip-row">
        <span><i className="tooltip-dot is-blue" />Clear Sky</span>
        <strong>{formatPower(point.clear_sky_kw)}</strong>
      </div>
      <div className="tooltip-row">
        <span><i className="tooltip-dot is-green" />Predicted</span>
        <strong>{formatPower(point.predicted_kw)}</strong>
      </div>
      <div className="tooltip-row">
        <span><i className="tooltip-dot is-yellow" />Actual</span>
        <strong>{formatPower(point.actual_kw)}</strong>
      </div>
    </div>
  );
}

export function ForecastChart({
  forecast,
  loading = false,
  fromMock = false,
}: {
  forecast: ForecastResponse;
  loading?: boolean;
  fromMock?: boolean;
}) {
  const [hoveredHour, setHoveredHour] = useState<number | null>(null);
  const points = forecast.forecast;
  const maximum = points.reduce(
    (highest, point) =>
      Math.max(highest, point.predicted_kw, point.clear_sky_kw, point.actual_kw ?? 0),
    0,
  );
  const unit = powerUnit(maximum);
  const yMax = maximum > 0 ? Math.ceil(maximum * 1.1) : 1;
  const axisTick = (value: number) =>
    unit === "MW"
      ? `${formatNumber(value / 1_000, value >= 100_000 ? 0 : 1)}`
      : formatNumber(value, value >= 10 ? 0 : 1);

  return (
    <ChartCard
      title="Energy Production Forecast"
      description="Next 24 hours · clear-sky reference, model prediction and measured output"
      chartLabel="Energy production forecast for the next 24 hours"
      className="forecast-card"
      action={
        <span className={`chart-chip ${fromMock ? "is-muted" : ""}`}>
          <CalendarRange size={14} aria-hidden="true" />
          {fromMock ? "Demo snapshot" : "Live model"}
        </span>
      }
      footer={
        <div className="chart-legend">
          <span><i className="legend-line is-blue is-dashed" />Clear Sky</span>
          <span><i className="legend-line is-green" />Predicted</span>
          <span><i className="legend-line is-yellow" />Actual</span>
          <span className="legend-note">Power ({unit})</span>
        </div>
      }
    >
      {loading && !points.length ? (
        <LoadingState label="Loading production forecast…" />
      ) : !points.length ? (
        <EmptyState message="No forecast points are available for this plant." />
      ) : (
        <div className="chart-container forecast-chart">
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={points}
              margin={{ top: 14, right: 18, bottom: 4, left: 0 }}
              onMouseMove={(state) => {
                const label = Number(state.activeLabel);
                setHoveredHour(Number.isFinite(label) ? label : null);
              }}
              onMouseLeave={() => setHoveredHour(null)}
            >
              <CartesianGrid stroke="var(--chart-grid)" strokeDasharray="3 6" vertical={false} />
              <XAxis
                dataKey="hour"
                type="number"
                domain={[0, 24]}
                ticks={[0, 4, 8, 12, 16, 20, 24]}
                tickFormatter={formatHourLabel}
                tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                axisLine={{ stroke: "var(--border)" }}
                tickLine={false}
                tickMargin={12}
              />
              <YAxis
                domain={[0, yMax]}
                tickFormatter={axisTick}
                tick={{ fill: "var(--text-muted)", fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={52}
                label={{
                  value: `Power (${unit})`,
                  angle: -90,
                  position: "insideLeft",
                  offset: 8,
                  fill: "var(--text-muted)",
                  fontSize: 11,
                }}
              />
              <Tooltip
                content={<ForecastTooltip />}
                cursor={{ stroke: "rgba(54, 230, 160, 0.28)", strokeWidth: 1 }}
              />
              {hoveredHour !== null ? (
                <ReferenceLine x={hoveredHour} stroke="rgba(54, 230, 160, 0.7)" strokeDasharray="4 4" />
              ) : (
                <ReferenceLine
                  x={new Date().getUTCHours()}
                  stroke="rgba(148, 163, 184, 0.4)"
                  strokeDasharray="3 7"
                />
              )}
              <Line
                type="monotone"
                dataKey="clear_sky_kw"
                name="Clear Sky"
                stroke="#3995FF"
                strokeWidth={2}
                strokeDasharray="7 7"
                dot={false}
                activeDot={{ r: 4, strokeWidth: 0, fill: "#3995FF" }}
                isAnimationActive
                animationDuration={900}
              />
              <Line
                type="monotone"
                dataKey="predicted_kw"
                name="Predicted"
                stroke="#36E6A0"
                strokeWidth={2.8}
                dot={false}
                activeDot={{ r: 5, strokeWidth: 3, stroke: "var(--surface)" }}
                isAnimationActive
                animationDuration={1_100}
              />
              <Line
                type="monotone"
                dataKey="actual_kw"
                name="Actual"
                stroke="#F5C542"
                strokeWidth={2.2}
                dot={false}
                activeDot={{ r: 4, strokeWidth: 2, stroke: "var(--surface)" }}
                connectNulls={false}
                isAnimationActive
                animationDuration={1_250}
              />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}
    </ChartCard>
  );
}
