import { Search } from "lucide-react";
import type { Alert } from "../../api/types";
import { EmptyState } from "../EmptyState";
import { SeverityBadge } from "../SeverityBadge";
import { StatusBadge } from "../StatusBadge";
import { TypeBadge } from "../TypeBadge";
import { formatDateTime } from "../../utils/format";

export function AlertsTable({
  alerts,
  totalCount,
  query,
  onQueryChange,
  statusFilter,
  onStatusFilter,
  typeFilter,
  onTypeFilter,
  severityFilter,
  onSeverityFilter,
}: {
  alerts: Alert[];
  totalCount: number;
  query: string;
  onQueryChange: (v: string) => void;
  statusFilter: string;
  onStatusFilter: (v: string) => void;
  typeFilter: string;
  onTypeFilter: (v: string) => void;
  severityFilter: string;
  onSeverityFilter: (v: string) => void;
}) {
  return (
    <section className="surface alerts-table-card" aria-label="Operational alerts">
      <div className="card-heading">
        <div><h2>Operational Alerts</h2><p>Filterable plant events and operator notifications</p></div>
      </div>
      <div className="table-toolbar">
        <div className="table-search">
          <Search size={15} aria-hidden="true" />
          <input value={query} onChange={(e) => onQueryChange(e.target.value)} placeholder="Search alerts..." aria-label="Search alerts" />
        </div>
        <select className="table-filter" aria-label="Filter by status" value={statusFilter} onChange={(e) => onStatusFilter(e.target.value)}>
          <option value="ALL">All statuses</option>
          <option value="OPEN">Open</option>
          <option value="ACKNOWLEDGED">Acknowledged</option>
          <option value="RESOLVED">Resolved</option>
        </select>
        <select className="table-filter" aria-label="Filter by type" value={typeFilter} onChange={(e) => onTypeFilter(e.target.value)}>
          <option value="ALL">All types</option>
          <option value="SOILING">Soiling</option>
          <option value="FAULT">Fault</option>
          <option value="CLIPPING">Clipping</option>
        </select>
        <select className="table-filter" aria-label="Filter by severity" value={severityFilter} onChange={(e) => onSeverityFilter(e.target.value)}>
          <option value="ALL">All severities</option>
          <option value="INFO">Info</option>
          <option value="WARNING">Warning</option>
          <option value="CRITICAL">Critical</option>
        </select>
        <span className="table-count">{alerts.length} of {totalCount}</span>
      </div>
      {alerts.length === 0 ? (
        <EmptyState message="No alerts match the current filters." />
      ) : (
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                <th>Severity</th>
                <th>Type</th>
                <th>Message</th>
                <th>Timestamp</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {alerts.map((alert) => (
                <tr key={alert.alert_id}>
                  <td><SeverityBadge severity={alert.severity} /></td>
                  <td><TypeBadge type={alert.alert_type} /></td>
                  <td className="table-message"><div>{alert.message}</div><div className="table-id">{alert.alert_id}</div></td>
                  <td>{formatDateTime(alert.created_at_utc)}</td>
                  <td><StatusBadge status={alert.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
