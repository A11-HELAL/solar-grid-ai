import type {
  Alert,
  AlertsResponse,
  ForecastRecord,
  ForecastResponse,
  Plant,
  PlantSummaryResponse,
  PlantsResponse,
  SoilingRecord,
  SoilingResponse,
} from "../api/types";
import { get } from "../api/client";
import { alertsMock, forecastMock, plantSummaryMock, plantsMock, soilingMock } from "../mocks";
import { isoDateOffset, toFiniteNumber } from "../utils/format";

type JsonRecord = Record<string, unknown>;
const asRecord = (v: unknown): JsonRecord | null =>
  typeof v === "object" && v !== null && !Array.isArray(v) ? (v as JsonRecord) : null;
const unwrapObject = (v: unknown): JsonRecord | null => {
  const r = asRecord(v);
  if (!r) return null;
  return asRecord(r.data) ?? r;
};
const unwrapArray = (v: unknown, ...keys: string[]): unknown[] => {
  if (Array.isArray(v)) return v;
  const r = asRecord(v);
  if (!r) return [];
  for (const k of keys) if (Array.isArray(r[k])) return r[k] as unknown[];
  const d = asRecord(r.data);
  if (d) for (const k of keys) if (Array.isArray(d[k])) return d[k] as unknown[];
  return [];
};
const pick = (r: JsonRecord, ...keys: string[]) => {
  for (const k of keys) if (r[k] !== undefined && r[k] !== null) return r[k];
  return undefined;
};
const text = (v: unknown) => (typeof v === "string" && v.trim() ? v : undefined);
const bool = (v: unknown) => {
  if (typeof v === "boolean") return v;
  if (typeof v === "number") return v !== 0;
  if (typeof v === "string") return ["true", "yes", "1"].includes(v.trim().toLowerCase());
  return false;
};
const list = (v: unknown) =>
  Array.isArray(v) ? v.filter((x): x is string => typeof x === "string") : undefined;

function normalizePlantSummary(payload: unknown): PlantSummaryResponse | null {
  const raw = unwrapObject(payload);
  if (!raw) return null;
  const s = asRecord(raw.summary) ?? raw;
  const mw = toFiniteNumber(pick(s, "current_power_mw"));
  return {
    plant_id: text(pick(s, "plant_id", "id")),
    status: text(pick(s, "status", "plant_status")),
    current_power_kw: toFiniteNumber(pick(s, "current_power_kw", "power_kw")) ?? (mw !== undefined ? mw * 1000 : undefined),
    next_24h_energy_kwh: toFiniteNumber(pick(s, "next_24h_energy_kwh", "forecast_energy_kwh", "energy_24h_kwh")),
    peak_power_kw: toFiniteNumber(pick(s, "peak_power_kw", "forecast_peak_kw")),
    current_soiling_loss_pct: toFiniteNumber(pick(s, "current_soiling_loss_pct", "soiling_loss_pct")),
    current_pr_tc: toFiniteNumber(pick(s, "current_pr_tc", "pr_tc", "performance_ratio")),
    efficiency_pr_pct: toFiniteNumber(pick(s, "efficiency_pr_pct", "efficiency_pct")),
    avg_irradiance_wm2: toFiniteNumber(pick(s, "avg_irradiance_wm2", "irradiance_wm2")),
    avg_temp_c: toFiniteNumber(pick(s, "avg_temp_c", "temperature_c")),
    operational_pct: toFiniteNumber(pick(s, "operational_pct", "availability_pct", "plant_availability_pct")),
    updated_at_utc: text(pick(s, "updated_at_utc", "updated_at", "timestamp_utc")),
    validation_flags: list(s.validation_flags),
    power_delta_pct: toFiniteNumber(pick(s, "power_delta_pct", "current_power_delta_pct")),
    energy_delta_pct: toFiniteNumber(pick(s, "energy_delta_pct", "forecast_energy_delta_pct")),
    soiling_delta_pct: toFiniteNumber(pick(s, "soiling_delta_pct", "soiling_change_pct")),
  };
}

function normalizePlants(payload: unknown): PlantsResponse | null {
  const plants: Plant[] = [];
  for (const item of unwrapArray(payload, "plants", "items")) {
    const r = asRecord(item);
    if (!r) continue;
    const plant_id = text(pick(r, "plant_id", "id"));
    const name = text(pick(r, "name", "plant_name"));
    if (!plant_id || !name) continue;
    plants.push({
      plant_id,
      name,
      capacity_kwp: toFiniteNumber(pick(r, "capacity_kwp", "capacity_kw")) ?? 0,
      inverter_max_kw: toFiniteNumber(pick(r, "inverter_max_kw", "inverter_cap_kw")) ?? 0,
      location: text(pick(r, "location", "site", "timezone")),
    });
  }
  return plants.length ? plants : null;
}

function normalizeForecastRecord(item: unknown, index: number): ForecastRecord | null {
  const r = asRecord(item);
  if (!r) return null;
  const predicted = toFiniteNumber(pick(r, "predicted_kw", "prediction_kw", "power_kw"));
  if (predicted === undefined) return null;
  const explicitHour = toFiniteNumber(pick(r, "hour"));
  let hour = explicitHour ?? index;
  if (explicitHour === undefined) {
    const ts = text(pick(r, "timestamp_utc", "ts_utc", "time"));
    if (ts) {
      const d = new Date(ts);
      if (!Number.isNaN(d.getTime())) hour = d.getUTCHours();
    }
  }
  return {
    hour,
    predicted_kw: predicted,
    clear_sky_kw: toFiniteNumber(pick(r, "clear_sky_kw", "clearsky_kw")) ?? predicted,
    raw_model_kw: toFiniteNumber(pick(r, "raw_model_kw")),
    actual_kw: toFiniteNumber(pick(r, "actual_kw", "measured_kw", "observed_kw")),
    guardrail_activated: bool(pick(r, "guardrail_activated", "guardrail")),
  };
}

function normalizeForecast(payload: unknown, plantId: string): ForecastResponse | null {
  const root = asRecord(payload) ? (asRecord((asRecord(payload) as JsonRecord).data) ?? (asRecord(payload) as JsonRecord)) : {};
  const forecast = unwrapArray(payload, "forecast", "records", "data")
    .map(normalizeForecastRecord)
    .filter((r): r is ForecastRecord => r !== null)
    .sort((a, b) => a.hour - b.hour);
  if (!forecast.length) return null;
  return {
    plant_id: text(pick(root, "plant_id")) ?? plantId,
    date: text(pick(root, "date", "forecast_date")) ?? isoDateOffset(0),
    forecast,
    next_24h_energy_kwh: toFiniteNumber(pick(root, "next_24h_energy_kwh", "total_kwh", "energy_kwh")),
    peak_power_kw: toFiniteNumber(pick(root, "peak_power_kw", "peak_kw")),
  };
}

function normalizeSoilingRecord(item: unknown): SoilingRecord | null {
  const r = asRecord(item);
  if (!r) return null;
  const date = text(pick(r, "date_utc", "date", "day"));
  const soiling = toFiniteNumber(pick(r, "soiling_loss_pct", "soiling_pct"));
  if (!date || soiling === undefined) return null;
  return {
    date_utc: date.slice(0, 10),
    pr_tc: toFiniteNumber(pick(r, "pr_tc", "pr_tc_daily", "performance_ratio", "pr")),
    pr_smooth: toFiniteNumber(pick(r, "pr_smooth", "smoothed_pr")),
    soiling_loss_pct: soiling,
    is_recovery_event: bool(pick(r, "is_recovery_event", "recovery_event")),
    status: text(pick(r, "status", "soiling_status")),
  };
}

function normalizeSoiling(payload: unknown): SoilingResponse | null {
  const records = unwrapArray(payload, "records", "history", "soiling", "data")
    .map(normalizeSoilingRecord)
    .filter((r): r is SoilingRecord => r !== null)
    .sort((a, b) => a.date_utc.localeCompare(b.date_utc));
  return records.length ? records : null;
}

function normalizeAlert(item: unknown, index: number): Alert | null {
  const r = asRecord(item);
  if (!r) return null;
  const message = text(pick(r, "message", "detail", "description"));
  const severity = text(pick(r, "severity", "level"));
  if (!message || !severity) return null;
  const reported = (text(pick(r, "alert_type", "rule_type", "type")) ?? "SYSTEM").toUpperCase();
  const alert_type = reported.includes("SOIL") ? "SOILING" : reported.includes("CLIP") ? "CLIPPING" : reported.includes("FAULT") ? "FAULT" : reported;
  const statusValue = text(pick(r, "status", "state"));
  return {
    alert_id: String(pick(r, "alert_id", "id") ?? `ALT-${index + 1}`),
    alert_type,
    severity: severity.toUpperCase(),
    message,
    created_at_utc: text(pick(r, "created_at_utc", "created_at", "ts_utc", "timestamp_utc")) ?? new Date().toISOString(),
    status: statusValue ? statusValue.toUpperCase() : bool(pick(r, "acknowledged")) ? "ACKNOWLEDGED" : "OPEN",
  };
}

function normalizeAlerts(payload: unknown): AlertsResponse | null {
  const alerts = unwrapArray(payload, "alerts", "records", "data")
    .map(normalizeAlert)
    .filter((a): a is Alert => a !== null)
    .sort((a, b) => new Date(b.created_at_utc).getTime() - new Date(a.created_at_utc).getTime());
  return alerts.length ? alerts : null;
}

export function getPlants() {
  return get<PlantsResponse>("/api/v1/plants", plantsMock, { normalize: normalizePlants });
}
export function getPlantSummary(plantId: string) {
  return get<PlantSummaryResponse>(`/api/v1/plants/${encodeURIComponent(plantId)}/summary`, plantSummaryMock, { normalize: normalizePlantSummary });
}
export function getForecast(plantId: string, date = isoDateOffset(0)) {
  return get<ForecastResponse>(
    `/api/v1/plants/${encodeURIComponent(plantId)}/forecast?date=${encodeURIComponent(date)}`,
    { ...forecastMock, date },
    { normalize: (payload) => normalizeForecast(payload, plantId) },
  );
}
export async function getSoiling(plantId: string, days = 30) {
  const primary = await get<SoilingResponse>(
    `/api/v1/plants/${encodeURIComponent(plantId)}/soiling?days=${days}`,
    soilingMock,
    { normalize: normalizeSoiling },
  );
  if (!primary.fromMock) return primary;
  if (!primary.error?.includes("404")) return primary;
  const legacy = await get<SoilingResponse>(
    `/api/v1/plants/${encodeURIComponent(plantId)}/health?days=${days}`,
    soilingMock,
    { normalize: normalizeSoiling },
  );
  return legacy.fromMock ? primary : { ...legacy, error: null };
}
export function getAlerts(plantId: string, limit = 20) {
  return get<AlertsResponse>(`/api/v1/plants/${encodeURIComponent(plantId)}/alerts?limit=${limit}`, alertsMock, { normalize: normalizeAlerts });
}
