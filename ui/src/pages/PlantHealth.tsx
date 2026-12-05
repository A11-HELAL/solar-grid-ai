import { useMemo, useState } from "react";
import { Droplets, Gauge, ShieldCheck, Wrench } from "lucide-react";
import { usePlantHealthData } from "../hooks/usePlantHealthData";
import { alertsMock, soilingMock } from "../mocks";
import { SOILING_THRESHOLD_PCT } from "../constants";
import { formatDateTime, formatPercent, formatRatioPercent } from "../utils/format";
import { PageHeader } from "../components/layout/PageHeader";
import { KpiCard } from "../components/common/KpiCard";
import { ErrorState } from "../components/ErrorState";
import { PageSkeleton } from "../components/PageSkeleton";
import { StatusBadge } from "../components/StatusBadge";
import { SoilingTrendChart } from "../components/plant-health/SoilingTrendChart";
import { SoilingAnalysis } from "../components/plant-health/SoilingAnalysis";
import { AlertsTable } from "../components/plant-health/AlertsTable";
import type { Plant } from "../api/types";

export function PlantHealth({
  plantId,
  plantName,
  plants,
  onPlantChange,
}: {
  plantId: string;
  plantName: string;
  plants: Plant[];
  onPlantChange: (id: string) => void;
}) {
  const { data, loading, error, fromMock, refresh, lastUpdated } = usePlantHealthData(plantId);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [typeFilter, setTypeFilter] = useState("ALL");
  const [severityFilter, setSeverityFilter] = useState("ALL");
  const [query, setQuery] = useState("");

  const records = data?.records ?? soilingMock;
  const alerts = data?.alerts ?? alertsMock;
  const latest = data?.latest ?? records[records.length - 1];
  const previous = data?.previous ?? records[records.length - 2];
  const status = data?.currentStatus ?? "HEALTHY";
  const recoveryCount = data?.recoveryEvents ?? records.filter((r) => r.is_recovery_event).length;

  const delta = latest && previous ? latest.soiling_loss_pct - previous.soiling_loss_pct : undefined;
  const deltaLabel = delta === undefined ? "—" : `${delta > 0 ? "+" : ""}${delta.toFixed(1)} pts`;
  const prDelta = latest?.pr_tc !== undefined && previous?.pr_tc !== undefined ? (latest.pr_tc - previous.pr_tc) * 100 : undefined;
  const prDeltaLabel = prDelta === undefined ? "—" : `${prDelta > 0 ? "+" : ""}${prDelta.toFixed(1)} pts`;

  const filteredAlerts = useMemo(() => {
    const q = query.trim().toLowerCase();
    return alerts.filter((a) => {
      if (statusFilter !== "ALL" && a.status.toUpperCase() !== statusFilter) return false;
      if (typeFilter !== "ALL" && a.alert_type.toUpperCase() !== typeFilter) return false;
      if (severityFilter !== "ALL" && a.severity.toUpperCase() !== severityFilter) return false;
      if (q && !`${a.message} ${a.alert_type} ${a.status} ${a.alert_id}`.toLowerCase().includes(q)) return false;
      return true;
    });
  }, [alerts, query, severityFilter, statusFilter, typeFilter]);

  return (
    <div className="page">
      <PageHeader
        eyebrow={plantName}
        title="Plant Health"
        subtitle="Monitor soiling, performance ratio and operational alerts."
        fromMock={fromMock}
        meta={
          <>
            <div className="plant-picker">
              <label htmlFor="plant-select">Plant</label>
              <select id="plant-select" value={plantId} onChange={(e) => onPlantChange(e.target.value)}>
                {plants.map((plant) => <option key={plant.plant_id} value={plant.plant_id}>{plant.plant_id}</option>)}
              </select>
            </div>
            <StatusBadge status={status} />
            <span className="plant-last-updated">Last updated {formatDateTime(lastUpdated ?? latest?.date_utc)}</span>
            {error ? <button type="button" className="text-button" onClick={refresh}>Retry</button> : null}
          </>
        }
      />

      {error && <ErrorState message={error} compact />}
      {loading && !data ? (
        <PageSkeleton label="Loading plant health" kpis={4} charts={2} />
      ) : (
        <>
          <section className="kpi-grid" aria-label="Plant health KPIs">
            <KpiCard title="Current Soiling Loss" value={formatPercent(latest?.soiling_loss_pct)} icon={Droplets} accent={(latest?.soiling_loss_pct ?? 0) >= SOILING_THRESHOLD_PCT ? "yellow" : "green"} delta={deltaLabel} deltaTone={delta !== undefined && delta <= 0 ? "positive" : delta !== undefined ? "negative" : "neutral"} detail={`Threshold ${formatPercent(SOILING_THRESHOLD_PCT)}`} />
            <KpiCard title="Current PR (Corrected)" value={formatRatioPercent(latest?.pr_tc)} icon={Gauge} accent="blue" delta={prDeltaLabel} deltaTone={prDelta !== undefined && prDelta >= 0 ? "positive" : prDelta !== undefined ? "negative" : "neutral"} detail="Temperature-corrected performance ratio" />
            <KpiCard title="Operational Status" value={status === "CLEANING RECOMMENDED" ? "Cleaning" : status === "FAULT DETECTED" ? "Fault" : "Healthy"} icon={ShieldCheck} accent={status === "HEALTHY" ? "green" : status === "FAULT DETECTED" ? "red" : "yellow"} detail="Based on active alerts and soiling" footer={<StatusBadge status={status} />} valueSize="small" />
            <KpiCard title="Recovery Events" value={String(recoveryCount)} icon={Wrench} accent="purple" detail={data?.lastRecoveryImprovement ? `Last recovery +${data.lastRecoveryImprovement.toFixed(1)} pts PR` : "Detected in last 30 days"} />
          </section>

          <div style={{ marginTop: 16 }}>
            <SoilingTrendChart records={records} loading={loading} />
          </div>

          <div className="section-grid">
            <SoilingAnalysis latest={latest} recoveryCount={recoveryCount} lastRecovery={data?.lastRecovery} />
            <div className="surface" style={{ padding: 20 }}>
              <div className="card-heading" style={{ padding: 0, border: 0, marginBottom: 10 }}>
                <div><h2>Health Summary</h2><p>Current plant condition</p></div>
              </div>
              <div className="insight-list" style={{ padding: 0 }}>
                <div className="insight-item"><span className="insight-icon is-yellow"><Droplets size={17} /></span><div><strong>Soiling</strong><p>{formatPercent(latest?.soiling_loss_pct)} loss vs {formatPercent(SOILING_THRESHOLD_PCT)} threshold.</p></div></div>
                <div className="insight-item"><span className="insight-icon is-blue"><Gauge size={17} /></span><div><strong>Performance ratio</strong><p>Corrected PR is {formatRatioPercent(latest?.pr_tc)}.</p></div></div>
                <div className="insight-item"><span className="insight-icon is-green"><ShieldCheck size={17} /></span><div><strong>Operational state</strong><p>{status === "HEALTHY" ? "No active critical faults detected." : status === "CLEANING RECOMMENDED" ? "Cleaning is recommended to recover yield." : "A fault condition requires operator attention."}</p></div></div>
              </div>
            </div>
          </div>

          <AlertsTable
            alerts={filteredAlerts}
            totalCount={alerts.length}
            query={query}
            onQueryChange={setQuery}
            statusFilter={statusFilter}
            onStatusFilter={setStatusFilter}
            typeFilter={typeFilter}
            onTypeFilter={setTypeFilter}
            severityFilter={severityFilter}
            onSeverityFilter={setSeverityFilter}
          />
        </>
      )}
    </div>
  );
}
