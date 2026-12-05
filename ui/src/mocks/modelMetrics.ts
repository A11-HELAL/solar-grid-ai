import type { ModelMetricsResponse } from "../api/types";
import { hoursAgo } from "../utils/format";

export const modelMetricsMock: ModelMetricsResponse = {
  evaluation_timestamp_utc: hoursAgo(2),
  models: [
    {
      model_id: "M0",
      name: "Clear Sky Baseline",
      nmae_pct: 16.8,
      rmse_kw: 1.12,
      skill_score: 0.08,
      active_is: false,
    },
    {
      model_id: "M1",
      name: "24h Persistence Baseline",
      nmae_pct: 13.4,
      rmse_kw: 0.94,
      skill_score: 0,
      active_is: false,
    },
    {
      model_id: "M2",
      name: "Standard XGBoost",
      nmae_pct: 9.2,
      rmse_kw: 0.63,
      skill_score: 0.33,
      active_is: false,
    },
    {
      model_id: "M3",
      name: "Physics-Guided XGBoost on Clear-Sky Ratio",
      nmae_pct: 7.8,
      rmse_kw: 0.51,
      skill_score: 0.45,
      active_is: true,
    },
    {
      model_id: "M4",
      name: "Deep Learning Benchmark",
      nmae_pct: 8.1,
      rmse_kw: 0.55,
      skill_score: 0.41,
      active_is: false,
    },
  ],
};
