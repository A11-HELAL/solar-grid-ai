import type { AlertsResponse } from "../api/types";
import { hoursAgo, minutesAgo } from "../utils/format";

export const alertsMock: AlertsResponse = [
  {
    alert_id: "ALT-2084",
    alert_type: "FAULT",
    severity: "WARNING",
    message: "High Temperature",
    created_at_utc: minutesAgo(12),
    status: "OPEN",
  },
  {
    alert_id: "ALT-2083",
    alert_type: "CLIPPING",
    severity: "WARNING",
    message: "Low Production Alert",
    created_at_utc: minutesAgo(48),
    status: "ACKNOWLEDGED",
  },
  {
    alert_id: "ALT-2082",
    alert_type: "SOILING",
    severity: "INFO",
    message: "All Systems Normal",
    created_at_utc: hoursAgo(2),
    status: "RESOLVED",
  },
  {
    alert_id: "ALT-2081",
    alert_type: "SOILING",
    severity: "WARNING",
    message: "Soiling loss reached 5.1% — cleaning scheduled for tomorrow.",
    created_at_utc: hoursAgo(19),
    status: "OPEN",
  },
  {
    alert_id: "ALT-2080",
    alert_type: "FAULT",
    severity: "CRITICAL",
    message: "Inverter INV-02 was offline for 12 minutes during peak production.",
    created_at_utc: hoursAgo(26),
    status: "RESOLVED",
  },
  {
    alert_id: "ALT-2079",
    alert_type: "CLIPPING",
    severity: "INFO",
    message: "AC output held at the inverter ceiling during peak irradiance.",
    created_at_utc: hoursAgo(31),
    status: "RESOLVED",
  },
  {
    alert_id: "ALT-2078",
    alert_type: "SOILING",
    severity: "INFO",
    message: "Recovery confirmed after module cleaning — soiling loss dropped 4.3 points.",
    created_at_utc: hoursAgo(52),
    status: "RESOLVED",
  },
  {
    alert_id: "ALT-2077",
    alert_type: "FAULT",
    severity: "WARNING",
    message: "String 4 current deviation detected against neighboring strings.",
    created_at_utc: hoursAgo(68),
    status: "OPEN",
  },
];
