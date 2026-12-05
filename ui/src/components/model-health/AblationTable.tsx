import { useMemo, useState } from "react";
import { ArrowDownUp } from "lucide-react";
import type { ModelMetric } from "../../api/types";
import { formatNumber } from "../../utils/format";
import { EmptyState } from "../EmptyState";
import { StatusBadge } from "../StatusBadge";

type SortKey = "model_id" | "nmae_pct" | "rmse_kw" | "skill_score";

export function AblationTable({ models }: { models: ModelMetric[] }) {
  const [sortKey, setSortKey] = useState<SortKey>("model_id");
  const [direction, setDirection] = useState<"asc" | "desc">("asc");
  const rows = useMemo(() => {
    const sorted = [...models].sort((a, b) => {
      const av = a[sortKey];
      const bv = b[sortKey];
      const base = typeof av === "string" && typeof bv === "string" ? av.localeCompare(bv) : Number(av) - Number(bv);
      return direction === "asc" ? base : -base;
    });
    return sorted;
  }, [direction, models, sortKey]);

  const toggle = (key: SortKey) => {
    if (key === sortKey) setDirection((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortKey(key); setDirection(key === "model_id" ? "asc" : "asc"); }
  };

  return (
    <section className="surface" aria-label="Ablation study table">
      <div className="card-heading">
        <div><h2>Ablation Study</h2><p>All candidate models and benchmark metrics</p></div>
      </div>
      {!rows.length ? <EmptyState message="No model metrics available." /> : (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th><button type="button" className="sort-button" onClick={() => toggle("model_id")}>Model <ArrowDownUp size={12} /></button></th>
                <th>Name</th>
                <th><button type="button" className="sort-button" onClick={() => toggle("nmae_pct")}>nMAE <ArrowDownUp size={12} /></button></th>
                <th><button type="button" className="sort-button" onClick={() => toggle("rmse_kw")}>RMSE <ArrowDownUp size={12} /></button></th>
                <th><button type="button" className="sort-button" onClick={() => toggle("skill_score")}>Skill Score <ArrowDownUp size={12} /></button></th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((m) => (
                <tr key={m.model_id} className={m.active_is ? "is-active-row" : ""}>
                  <td>
                    <div className="model-cell">
                      <span className={`model-code ${m.active_is ? "is-active" : ""}`}>{m.model_id}</span>
                    </div>
                  </td>
                  <td className="table-message">{m.name}</td>
                  <td>{formatNumber(m.nmae_pct, 1)}%</td>
                  <td>{formatNumber(m.rmse_kw, 2)} kW</td>
                  <td className={m.skill_score >= 0 ? "text-green" : "text-red"}>{formatNumber(m.skill_score, 2)}</td>
                  <td>{m.active_is ? <StatusBadge status="ACTIVE" /> : <span className="text-muted">—</span>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
