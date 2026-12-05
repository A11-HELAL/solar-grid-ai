import { useCallback } from "react";
import type { ApiResult } from "../api/client";
import type { MetamorphicResponse, ModelMetric, ModelMetricsResponse } from "../api/types";
import { PASS_RATE_THRESHOLD } from "../constants";
import { getMetamorphicTests, getModelMetrics } from "../services/modelService";
import { useAsyncData } from "./useAsyncData";

export type GateStatus = "PASSED" | "FAILED" | "UNAVAILABLE";

export interface ModelHealthData {
  models: ModelMetric[];
  metamorphic: MetamorphicResponse;
  activeModel?: ModelMetric;
  passRate?: number;
  gateStatus: GateStatus;
  threshold: number;
  totalTests: number;
  evaluationTimestamp?: string;
  sources: { metrics: boolean; metamorphic: boolean };
}

function combine(
  metricsResult: ApiResult<ModelMetricsResponse>,
  metamorphicResult: ApiResult<MetamorphicResponse>,
): ApiResult<ModelHealthData> {
  const models = [...metricsResult.data.models].sort((a, b) =>
    a.model_id.localeCompare(b.model_id),
  );
  const activeModel = models.find((model) => model.active_is);
  const rawPassRate =
    metamorphicResult.data.pass_rate_pct ??
    (metamorphicResult.data.tests.length
      ? (metamorphicResult.data.tests.filter((test) => test.test_result === "PASS").length /
          metamorphicResult.data.tests.filter((test) => test.test_result !== "UNAVAILABLE").length) *
        100
      : undefined);
  const passRate =
    rawPassRate !== undefined && Number.isFinite(rawPassRate)
      ? Number(rawPassRate.toFixed(1))
      : undefined;
  const threshold = metamorphicResult.data.threshold_pct ?? PASS_RATE_THRESHOLD;
  const gateStatus: GateStatus =
    passRate === undefined ? "UNAVAILABLE" : passRate >= threshold ? "PASSED" : "FAILED";

  return {
    data: {
      models,
      metamorphic: metamorphicResult.data,
      activeModel,
      passRate,
      gateStatus,
      threshold,
      totalTests: metamorphicResult.data.total_tests ?? metamorphicResult.data.tests.length,
      evaluationTimestamp:
        metamorphicResult.data.evaluation_timestamp_utc ??
        metricsResult.data.evaluation_timestamp_utc,
      sources: {
        metrics: metricsResult.fromMock,
        metamorphic: metamorphicResult.fromMock,
      },
    },
    fromMock: metricsResult.fromMock || metamorphicResult.fromMock,
    error: metricsResult.error ?? metamorphicResult.error,
    lastUpdated: new Date().toISOString(),
  };
}

export function useModelHealthData(refreshKey = 0) {
  const loader = useCallback(async () => {
    const [metrics, metamorphic] = await Promise.all([
      getModelMetrics(),
      getMetamorphicTests(),
    ]);
    return combine(metrics, metamorphic);
  }, []);
  return useAsyncData(loader, refreshKey);
}
