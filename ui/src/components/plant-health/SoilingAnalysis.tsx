import type { SoilingRecord } from "../../api/types";
import { SOILING_THRESHOLD_PCT } from "../../constants";
import { CircularProgress } from "../common/CircularProgress";
import { formatPercent, formatRatioPercent, formatShortDate } from "../../utils/format";

export function SoilingAnalysis({ latest, recoveryCount, lastRecovery }: { latest?: SoilingRecord; recoveryCount: number; lastRecovery?: SoilingRecord }) {
  const loss = latest?.soiling_loss_pct ?? 0;
  const cleaningRecommended = loss >= SOILING_THRESHOLD_PCT;
  const status = cleaningRecommended ? "Cleaning recommended" : "Within safe range";
  return (
    <section className="surface soiling-analysis" aria-label="Soiling analysis">
      <div className="card-heading">
        <div><h2>Soiling Analysis</h2><p>Current loss, threshold and recovery history</p></div>
        <span className={`health-pill ${cleaningRecommended ? "is-warning" : "is-good"}`}>{status}</span>
      </div>
      <div className="soiling-analysis-body">
        <CircularProgress value={Math.min(100, (loss / 10) * 100)} size={160} color={cleaningRecommended ? "var(--yellow)" : "var(--green)"} label="Current soiling loss">
          <strong>{formatPercent(loss)}</strong>
          <span>Soiling loss</span>
        </CircularProgress>
        <div className="soiling-analysis-summary">
          <div><small>Cleaning threshold</small><strong>{formatPercent(SOILING_THRESHOLD_PCT)}</strong></div>
          <div><small>Corrected PR</small><strong>{formatRatioPercent(latest?.pr_tc)}</strong></div>
          <div><small>Recovery events (30d)</small><strong>{recoveryCount}</strong></div>
          <div><small>Last recovery</small><strong>{formatShortDate(lastRecovery?.date_utc)}</strong></div>
        </div>
        <div className={`recommendation ${cleaningRecommended ? "" : "is-good"}`}>
          {cleaningRecommended
            ? "Soiling has crossed the 5% threshold. Schedule module cleaning to recover expected generation."
            : "Soiling is below the cleaning threshold. Continue monitoring and clean when loss approaches 5%."}
        </div>
      </div>
    </section>
  );
}
