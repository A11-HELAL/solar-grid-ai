import { useCallback } from "react";
import type { ApiResult } from "../api/client";
import type {
  AlertsResponse,
  ForecastResponse,
  PlantSummaryResponse,
  SoilingResponse,
} from "../api/types";
import { getAlerts, getForecast, getPlantSummary, getSoiling } from "../services/plantService";
import { useAsyncData } from "./useAsyncData";

export interface DashboardData {
  summary: PlantSummaryResponse;
  forecast: ForecastResponse;
  soiling: SoilingResponse;
  alerts: AlertsResponse;
  sources: { summary: boolean; forecast: boolean; soiling: boolean; alerts: boolean };
}

function mergeDashboardData(
  summaryResult: ApiResult<PlantSummaryResponse>,
  forecastResult: ApiResult<ForecastResponse>,
  soilingResult: ApiResult<SoilingResponse>,
  alertsResult: ApiResult<AlertsResponse>,
): ApiResult<DashboardData> {
  const forecast = forecastResult.data;
  const soiling = soilingResult.data;
  const summaryBase = summaryResult.data;
  const latestSoiling = soiling.length ? soiling[soiling.length - 1] : undefined;
  const liveForecast = !forecastResult.fromMock;
  const liveSoiling = !soilingResult.fromMock;

  const currentHour = new Date().getUTCHours();
  const currentForecastPoint = forecast.forecast.find((point) => point.hour === currentHour);
  const derivedCurrent = currentForecastPoint?.predicted_kw;
  const derivedPeak =
    forecast.peak_power_kw ??
    (forecast.forecast.length
      ? Math.max(...forecast.forecast.map((point) => point.predicted_kw))
      : undefined);
  const derivedEnergy =
    forecast.next_24h_energy_kwh ??
    (forecast.forecast.length
      ? forecast.forecast.reduce((total, point) => total + point.predicted_kw, 0)
      : undefined);

  const summary: PlantSummaryResponse = {
    ...summaryBase,
    current_power_kw:
      summaryResult.fromMock && liveForecast
        ? derivedCurrent ?? summaryBase.current_power_kw
        : summaryBase.current_power_kw ?? derivedCurrent,
    peak_power_kw:
      summaryResult.fromMock && liveForecast
        ? derivedPeak ?? summaryBase.peak_power_kw
        : summaryBase.peak_power_kw ?? derivedPeak,
    next_24h_energy_kwh:
      summaryResult.fromMock && liveForecast
        ? derivedEnergy ?? summaryBase.next_24h_energy_kwh
        : summaryBase.next_24h_energy_kwh ?? derivedEnergy,
    current_soiling_loss_pct:
      summaryResult.fromMock && liveSoiling
        ? latestSoiling?.soiling_loss_pct ?? summaryBase.current_soiling_loss_pct
        : summaryBase.current_soiling_loss_pct ?? latestSoiling?.soiling_loss_pct,
    current_pr_tc:
      summaryResult.fromMock && liveSoiling
        ? latestSoiling?.pr_tc ?? summaryBase.current_pr_tc
        : summaryBase.current_pr_tc ?? latestSoiling?.pr_tc,
  };

  return {
    data: {
      summary,
      forecast,
      soiling,
      alerts: alertsResult.data,
      sources: {
        summary: summaryResult.fromMock,
        forecast: forecastResult.fromMock,
        soiling: soilingResult.fromMock,
        alerts: alertsResult.fromMock,
      },
    },
    fromMock:
      summaryResult.fromMock ||
      forecastResult.fromMock ||
      soilingResult.fromMock ||
      alertsResult.fromMock,
    error:
      summaryResult.error ??
      forecastResult.error ??
      soilingResult.error ??
      alertsResult.error,
    lastUpdated: new Date().toISOString(),
  };
}

export function useDashboardData(plantId: string, refreshKey = 0) {
  const loader = useCallback(async () => {
    const [summary, forecast, soiling, alerts] = await Promise.all([
      getPlantSummary(plantId),
      getForecast(plantId),
      getSoiling(plantId, 30),
      getAlerts(plantId, 8),
    ]);
    return mergeDashboardData(summary, forecast, soiling, alerts);
  }, [plantId]);

  return useAsyncData(loader, refreshKey);
}
