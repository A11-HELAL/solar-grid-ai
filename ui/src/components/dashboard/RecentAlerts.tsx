import { ArrowUpRight } from "lucide-react";
import type { AlertsResponse } from "../../api/types";
import { EmptyState } from "../EmptyState";
import { SeverityBadge } from "../SeverityBadge";
import { TypeBadge } from "../TypeBadge";
import { formatRelativeTime } from "../../utils/format";

export function RecentAlerts({ alerts, onViewAll }: { alerts: AlertsResponse; onViewAll?: () => void }) {
  return (
    <section className="surface alerts-card" aria-label="Recent alerts">
      <div className="card-heading">
        <div><h2>Recent Alerts</h2><p>Latest plant events and notifications</p></div>
        {onViewAll && <button type="button" className="text-button" onClick={onViewAll}>View all <ArrowUpRight size={14} /></button>}
      </div>
      <div className="alert-list">
        {alerts.length === 0 ? <EmptyState message="No recent alerts." compact /> : alerts.slice(0, 5).map((alert) => (
          <div className="alert-row" key={alert.alert_id}>
            <TypeBadge type={alert.alert_type} />
            <div className="alert-message"><strong>{alert.message}</strong><small>{formatRelativeTime(alert.created_at_utc)} · {alert.status.toLowerCase()}</small></div>
            <SeverityBadge severity={alert.severity} />
          </div>
        ))}
      </div>
    </section>
  );
}
