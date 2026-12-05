import type { GateStatus } from "../../hooks/useModelHealthData";
import { CircularProgress } from "../common/CircularProgress";
import { StatusBadge } from "../StatusBadge";
import { formatPercent } from "../../utils/format";

export function PhysicsGate({
  passRate,
  threshold,
  total,
  gateStatus,
}: {
  passRate?: number;
  threshold: number;
  total: number;
  gateStatus: GateStatus;
}) {
  const passed = gateStatus === "PASSED";
  return (
    <section className="surface gate-card" aria-label="Overall physics gate">
      <div className="card-heading">
        <div><h2>Overall Physics Gate</h2><p>Metamorphic pass-rate acceptance gate</p></div>
        <StatusBadge status={gateStatus === "UNAVAILABLE" ? "UNAVAILABLE" : gateStatus} />
      </div>
      <div className="gate-body">
        <CircularProgress value={passRate ?? 0} size={168} color={passed ? "var(--green)" : gateStatus === "FAILED" ? "var(--red)" : "var(--text-muted)"} label="Physics gate pass rate">
          <strong>{passRate === undefined ? "—" : formatPercent(passRate, 1)}</strong>
          <span>Pass rate</span>
        </CircularProgress>
        <div className="gate-threshold"><span>Acceptance threshold</span><strong>{formatPercent(threshold, 0)}</strong></div>
        <div className="gate-threshold"><span>Total tests</span><strong>{total}</strong></div>
        <p className="text-muted" style={{ fontSize: 11, lineHeight: 1.5 }}>
          {gateStatus === "UNAVAILABLE"
            ? "Physics validation results are unavailable."
            : passed
              ? "The active model satisfies the required physical consistency threshold."
              : "The active model is below the required physical consistency threshold."}
        </p>
      </div>
    </section>
  );
}
