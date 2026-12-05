export type PageId = "dashboard" | "plant-health" | "model-health";

export const SOILING_THRESHOLD_PCT = 5.0;
export const PASS_RATE_THRESHOLD = 95;

export const NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard", path: "/" },
  { id: "plant-health", label: "Plant Health", path: "/plant-health" },
  { id: "model-health", label: "Model Health", path: "/model-health" },
] as const;

export const STATUS_LABELS: Record<string, string> = {
  HEALTHY: "Healthy",
  OK: "OK",
  STABLE: "Stable",
  ONLINE: "Online",
  OPERATIONAL: "Operational",
  "MOCK MODE": "Mock Mode",
  WARNING: "Warning",
  "CLEANING RECOMMENDED": "Cleaning Recommended",
  CLEANING: "Cleaning",
  FAULT: "Fault",
  "FAULT DETECTED": "Fault Detected",
  CRITICAL: "Critical",
  PASS: "PASS",
  FAIL: "FAIL",
  PASSED: "PASSED",
  FAILED: "FAILED",
  UNAVAILABLE: "Unavailable",
  OPEN: "Open",
  ACKNOWLEDGED: "Acknowledged",
  RESOLVED: "Resolved",
  RECOVERY: "Recovery",
};

export const STATUS_COLORS: Record<string, string> = {
  HEALTHY: "var(--green)",
  OK: "var(--green)",
  STABLE: "var(--green)",
  ONLINE: "var(--green)",
  OPERATIONAL: "var(--green)",
  WARNING: "var(--yellow)",
  "CLEANING RECOMMENDED": "var(--yellow)",
  CLEANING: "var(--yellow)",
  "MOCK MODE": "var(--yellow)",
  FAULT: "var(--red)",
  "FAULT DETECTED": "var(--red)",
  CRITICAL: "var(--red)",
  PASS: "var(--green)",
  PASSED: "var(--green)",
  FAIL: "var(--red)",
  FAILED: "var(--red)",
  UNAVAILABLE: "var(--text-muted)",
  OPEN: "var(--blue)",
  ACKNOWLEDGED: "var(--yellow)",
  RESOLVED: "var(--green)",
  RECOVERY: "var(--green)",
};

export const SEVERITY_LABELS: Record<string, string> = {
  INFO: "Info",
  WARNING: "Warning",
  CRITICAL: "Critical",
};

export const SEVERITY_COLORS: Record<string, string> = {
  INFO: "var(--blue)",
  WARNING: "var(--yellow)",
  CRITICAL: "var(--red)",
};

export const ALERT_TYPE_LABELS: Record<string, string> = {
  SOILING: "Soiling",
  FAULT: "Fault",
  CLIPPING: "Clipping",
};

export const ALERT_TYPE_COLORS: Record<string, string> = {
  SOILING: "var(--yellow)",
  FAULT: "var(--red)",
  CLIPPING: "var(--blue)",
};

export const MODEL_COLORS: Record<string, string> = {
  M0: "#3995FF",
  M1: "#A56BFF",
  M2: "#F5C542",
  M3: "#36E6A0",
  M4: "#F05265",
};

export const MODEL_NAMES: Record<string, string> = {
  M0: "Clear Sky Baseline",
  M1: "24h Persistence Baseline",
  M2: "Standard XGBoost",
  M3: "Physics-Guided XGBoost on Clear-Sky Ratio",
  M4: "Deep Learning Benchmark",
};

export const METAMORPHIC_CATALOG: Record<
  string,
  { name: string; description: string }
> = {
  MR1: {
    name: "Night Zeroing",
    description:
      "Predicted power must be exactly 0 kW whenever the sun is below the horizon.",
  },
  MR2: {
    name: "Cloud Cover Monotonicity",
    description:
      "Increasing cloud cover must never increase the predicted generation.",
  },
  MR3: {
    name: "POA Irradiance Monotonicity",
    description:
      "Increasing plane-of-array irradiance must never decrease predicted output.",
  },
  MR4: {
    name: "High Temperature Derating",
    description:
      "Higher module temperature must produce a physically consistent power derating.",
  },
  MR5: {
    name: "Inverter AC Ceiling Respect",
    description:
      "Predicted AC power must always respect the configured inverter ceiling.",
  },
  MR6: {
    name: "Clear-Sky Envelope Respect",
    description:
      "Predictions must remain inside the clear-sky physical generation envelope.",
  },
  MR7: {
    name: "Dawn/Dusk Symmetry",
    description:
      "Equivalent irradiance at dawn and dusk should produce comparable output.",
  },
  MR8: {
    name: "Zero Irradiance Zero Output",
    description:
      "Zero irradiance must yield exactly zero AC output under every condition.",
  },
};
