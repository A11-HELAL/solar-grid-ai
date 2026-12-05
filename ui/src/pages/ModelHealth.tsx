import { BrainCircuit, Gauge, ShieldCheck, Sigma } from "lucide-react";
import { useModelHealthData } from "../hooks/useModelHealthData";
import { modelMetricsMock, metamorphicMock } from "../mocks";
import { formatDateTime, formatNumber, formatPercent } from "../utils/format";
import { PageHeader } from "../components/layout/PageHeader";
import { KpiCard } from "../components/common/KpiCard";
import { ErrorState } from "../components/ErrorState";
import { PageSkeleton } from "../components/PageSkeleton";
import { ModelComparisonChart } from "../components/model-health/ModelComparisonChart";
import { AblationTable } from "../components/model-health/AblationTable";
import { PhysicsGate } from "../components/model-health/PhysicsGate";
import { MetamorphicCards } from "../components/model-health/MetamorphicCards";

export function ModelHealth() {
  const { data, loading, error, fromMock, refresh } = useModelHealthData();
  const models = data?.models ?? modelMetricsMock.models;
  const metamorphic = data?.metamorphic ?? metamorphicMock;
  const active = data?.activeModel ?? models.find((m) => m.active_is) ?? models[3];
  const passRate = data?.passRate ?? metamorphic.pass_rate_pct;
  const threshold = data?.threshold ?? metamorphic.threshold_pct ?? 95;
  const gateStatus = data?.gateStatus ?? "PASSED";
  const total = data?.totalTests ?? metamorphic.tests.length;

  return (
    <div className="page">
      <PageHeader
        eyebrow="Model governance"
        title="Model Health"
        subtitle="Monitor forecasting model performance and physical consistency."
        fromMock={fromMock}
        meta={error ? <button type="button" className="text-button" onClick={refresh}>Retry</button> : undefined}
      />
      {error && <ErrorState message={error} compact />}
      {loading && !data ? (
        <PageSkeleton label="Loading model health" kpis={4} charts={2} />
      ) : (
        <>
          <section className="kpi-grid" aria-label="Model health KPIs">
            <KpiCard title="Active Model" value={active?.model_id ?? "—"} icon={BrainCircuit} accent="green" detail={active?.name ?? "No active model"} valueSize="small" />
            <KpiCard title="nMAE" value={active ? `${formatNumber(active.nmae_pct, 1)}%` : "—"} icon={Gauge} accent="blue" detail="Normalized mean absolute error" />
            <KpiCard title="RMSE" value={active ? `${formatNumber(active.rmse_kw, 2)} kW` : "—"} icon={Sigma} accent="purple" detail="Root mean square error" />
            <KpiCard title="Physics Gate" value={gateStatus === "UNAVAILABLE" ? "—" : gateStatus === "PASSED" ? "Passed" : "Failed"} icon={ShieldCheck} accent={gateStatus === "PASSED" ? "green" : gateStatus === "FAILED" ? "red" : "yellow"} detail={passRate === undefined ? "Awaiting evaluation" : `${formatPercent(passRate, 1)} pass rate`} valueSize="small" />
          </section>

          <div style={{ marginTop: 16 }}>
            <ModelComparisonChart models={models} loading={loading} />
          </div>

          <div className="model-grid">
            <AblationTable models={models} />
            <PhysicsGate passRate={passRate} threshold={threshold} total={total} gateStatus={gateStatus} />
          </div>

          <MetamorphicCards tests={metamorphic.tests} threshold={threshold} />

          <div style={{ marginTop: 14, fontSize: 10.5, color: "var(--text-muted)" }}>
            Last evaluation: {formatDateTime(data?.evaluationTimestamp ?? metamorphic.evaluation_timestamp_utc ?? modelMetricsMock.evaluation_timestamp_utc)}
          </div>
        </>
      )}
    </div>
  );
}
