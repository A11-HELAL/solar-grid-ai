import { useCallback } from "react";
import type { ApiResult } from "../api/client";
import type { Alert, AlertsResponse, SoilingRecord, SoilingResponse } from "../api/types";
import { SOILING_THRESHOLD_PCT } from "../constants";
import { getAlerts, getSoiling } from "../services/plantService";
import { useAsyncData } from "./useAsyncData";

export type PlantOperationalStatus =
  | "HEALTHY"
  | "CLEANING RECOMMENDED"
  | "FAULT DETECTED";

export interface PlantHealthData {
  records: SoilingResponse;
  alerts: AlertsResponse;
  latest?: SoilingRecord;
  previous?: SoilingRecord;
  currentStatus: PlantOperationalStatus;
  recoveryEvents: number;
  lastRecovery?: SoilingRecord;
  lastRecoveryImprovement?: number;
  activeFaults: Alert[];
  sources: { soiling: boolean; alerts: boolean };
}

function deriveStatus(latest: SoilingRecord | undefined, alerts: AlertsResponse): PlantOperationalStatus {
  const hasActiveCriticalFault = alerts.some(
    (alert) =>
      alert.alert_type === "FAULT" &&
      alert.severity === "CRITICAL" &&
      alert.status !== "RESOLVED",
  );
  if (hasActiveCriticalFault) return "FAULT DETECTED";
  if (latest) {
    if (latest.soiling_loss_pct >= SOILING_THRESHOLD_PCT) return "CLEANING RECOMMENDED";
    const normalized = (latest.status ?? "").toUpperCase();
    if (normalized.includes("FAULT")) return "FAULT DETECTED";
    if (normalized.includes("CLEAN")) return "CLEANING RECOMMENDED";
  }
  return "HEALTHY";
}

function combine(
  soilingResult: ApiResult<SoilingResponse>,
  alertsResult: ApiResult<AlertsResponse>,
): ApiResult<PlantHealthData> {
  const records = soilingResult.data;
  const latest = records.length ? records[records.length - 1] : undefined;
  const previous = records.length > 1 ? records[records.length - 2] : undefined;
  const recoveryRecords = records.filter((record) => record.is_recovery_event);
  const lastRecovery = recoveryRecords.length ? recoveryRecords[recoveryRecords.length - 1] : undefined;
  const recoveryIndex = lastRecovery ? records.findIndex((record) => record.date_utc === lastRecovery.date_utc) : -1;
  const beforeRecovery = recoveryIndex > 0 ? records[recoveryIndex - 1] : undefined;
  const lastRecoveryImprovement =
    lastRecovery && beforeRecovery
      ? Number((beforeRecovery.soiling_loss_pct - lastRecovery.soiling_loss_pct).toFixed(1))
      : undefined;

  return {
    data: {
      records,
      alerts: alertsResult.data,
      latest,
      previous,
      currentStatus: deriveStatus(latest, alertsResult.data),
      recoveryEvents: recoveryRecords.length,
      lastRecovery,
      lastRecoveryImprovement,
      activeFaults: alertsResult.data.filter(
        (alert) => alert.alert_type === "FAULT" && alert.status !== "RESOLVED",
      ),
      sources: { soiling: soilingResult.fromMock, alerts: alertsResult.fromMock },
    },
    fromMock: soilingResult.fromMock || alertsResult.fromMock,
    error: soilingResult.error ?? alertsResult.error,
    lastUpdated: new Date().toISOString(),
  };
}

export function usePlantHealthData(plantId: string, refreshKey = 0) {
  const loader = useCallback(async () => {
    const [soiling, alerts] = await Promise.all([
      getSoiling(plantId, 30),
      getAlerts(plantId, 30),
    ]);
    return combine(soiling, alerts);
  }, [plantId]);
  return useAsyncData(loader, refreshKey);
}
