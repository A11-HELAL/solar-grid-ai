import { Activity, Sun, TrendingUp, TriangleAlert } from "lucide-react";
import { useDashboardData } from "../hooks/useDashboardData";
import { alertsMock, forecastMock, plantSummaryMock, soilingMock } from "../mocks";
import { formatEnergy, formatPercent, formatPower, formatSignedPercent } from "../utils/format";
import { PageHeader } from "../components/layout/PageHeader";
import { KpiCard } from "../components/common/KpiCard";
import { ForecastChart } from "../components/dashboard/ForecastChart";
import { PlantStatusCard } from "../components/dashboard/PlantStatusCard";
import { PlantHealthOverview } from "../components/dashboard/PlantHealthOverview";
import { RecentAlerts } from "../components/dashboard/RecentAlerts";
import { KeyInsights } from "../components/dashboard/KeyInsights";
import { ErrorState } from "../components/ErrorState";
import { PageSkeleton } from "../components/PageSkeleton";

export function Dashboard({ plantId, plantName }: { plantId: string; plantName: string }) {
  const { data, loading, error, fromMock, refresh } = useDashboardData(plantId);
  const summary = data?.summary ?? plantSummaryMock;
  const forecast = data?.forecast ?? forecastMock;
  const soiling = data?.soiling ?? soilingMock;
  const alerts = data?.alerts ?? alertsMock;

  const powerDelta = summary.power_delta_pct ?? 6.2;
  const energyDelta = summary.energy_delta_pct ?? 4.8;
  const soilingDelta = summary.soiling_delta_pct ?? -0.7;
  const sparkPower = forecast.forecast.map((p) => p.predicted_kw / 1000);
  const sparkEnergy = forecast.forecast.map((_, i) => (i + 1) * (summary.next_24h_energy_kwh ?? 8_760_000) / 24 / 1000);
  const sparkSoiling = soiling.slice(-12).map((r) => r.soiling_loss_pct);

  return (
    <div className="page">
      <PageHeader
        eyebrow={plantName}
        title="Dashboard"
        subtitle="Real-time overview of plant performance, forecast and operational health."
        fromMock={fromMock}
        meta={error ? <button type="button" className="text-button" onClick={refresh}>Retry</button> : undefined}
      />

      {error && <ErrorState message={error} compact />}
      {loading && !data ? (
        <PageSkeleton label="Loading dashboard" kpis={4} charts={2} />
      ) : (
        <>
          <section className="kpi-grid" aria-label="Key performance indicators">
            <KpiCard title="Current Power" value={formatPower(summary.current_power_kw)} icon={Sun} accent="green" delta={formatSignedPercent(powerDelta)} deltaTone={powerDelta >= 0 ? "positive" : "negative"} detail="vs. same hour yesterday" sparkline={sparkPower} sparkColor="var(--green)" />
            <KpiCard title="Next 24h Energy" value={formatEnergy(summary.next_24h_energy_kwh)} icon={Activity} accent="blue" delta={formatSignedPercent(energyDelta)} deltaTone={energyDelta >= 0 ? "positive" : "negative"} detail="forecast total" sparkline={sparkEnergy} sparkColor="var(--blue)" />
            <KpiCard title="Peak Power Today" value={formatPower(summary.peak_power_kw)} icon={TrendingUp} accent="yellow" delta="—" deltaTone="neutral" detail="forecast maximum" sparkline={sparkPower} sparkColor="var(--yellow)" />
            <KpiCard title="Soiling Loss" value={formatPercent(summary.current_soiling_loss_pct)} icon={TriangleAlert} accent={ (summary.current_soiling_loss_pct ?? 0) >= 5 ? "red" : "yellow"} delta={formatSignedPercent(soilingDelta)} deltaTone={soilingDelta <= 0 ? "positive" : "negative"} detail="cleaning threshold 5.0%" sparkline={sparkSoiling} sparkColor="var(--yellow)" />
          </section>

          <div className="dashboard-grid">
            <ForecastChart forecast={forecast} loading={loading} fromMock={fromMock && !!error} />
            <PlantStatusCard summary={summary} loading={loading} />
          </div>

          <div className="dashboard-grid">
            <PlantHealthOverview soiling={soiling} />
            <RecentAlerts alerts={alerts} onViewAll={() => { window.history.pushState({}, "", "/plant-health"); window.dispatchEvent(new PopStateEvent("popstate")); }} />
          </div>

          <div style={{ marginTop: 16 }}>
            <KeyInsights forecast={forecast} soiling={soiling} />
          </div>
        </>
      )}
    </div>
  );
}
