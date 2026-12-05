import { Lightbulb, Sparkles, TrendingUp } from "lucide-react";
import type { ForecastResponse, SoilingResponse } from "../../api/types";
import { formatHourLabel, formatPercent, formatPower } from "../../utils/format";

export function KeyInsights({ forecast, soiling }: { forecast: ForecastResponse; soiling: SoilingResponse }) {
  const peak = forecast.forecast.reduce((best, point) => point.predicted_kw > best.predicted_kw ? point : best, forecast.forecast[0]);
  const latest = soiling[soiling.length - 1];
  const guardrails = forecast.forecast.filter((p) => p.guardrail_activated).length;
  return (
    <section className="surface insights-card" aria-label="Key insights">
      <div className="card-heading"><div><h2>Key Insights</h2><p>Automated observations from today’s data</p></div></div>
      <div className="insight-list">
        <div className="insight-item"><span className="insight-icon is-green"><TrendingUp size={17} /></span><div><strong>Peak generation window</strong><p>Output is forecast to peak around {peak ? formatHourLabel(peak.hour) : "—"} at {formatPower(peak?.predicted_kw)}.</p></div></div>
        <div className="insight-item"><span className="insight-icon is-yellow"><Sparkles size={17} /></span><div><strong>Soiling trend</strong><p>Current loss is {formatPercent(latest?.soiling_loss_pct)}. {latest && latest.soiling_loss_pct >= 5 ? "Cleaning is recommended." : "Panels remain within the 5% cleaning threshold."}</p></div></div>
        <div className="insight-item"><span className="insight-icon is-blue"><Lightbulb size={17} /></span><div><strong>Physics guardrails</strong><p>{guardrails ? `${guardrails} forecast point${guardrails > 1 ? "s were" : " was"} clipped to respect the inverter ceiling.` : "No guardrail activations in the current forecast."}</p></div></div>
      </div>
    </section>
  );
}
