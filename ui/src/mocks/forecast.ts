import type { ForecastResponse } from "../api/types";
import { isoDateOffset } from "../utils/format";

const predictedKw = [
  0, 0, 0, 0, 0, 0.32, 0.95, 1.8, 2.7, 3.6, 4.3, 4.85, 5.0, 4.95, 4.7, 4.1,
  3.2, 2.1, 1.1, 0.42, 0.1, 0, 0, 0,
];
const clearSkyKw = [
  0, 0, 0, 0, 0, 0.45, 1.15, 2.1, 3.1, 4.0, 4.7, 5.15, 5.35, 5.3, 5.1, 4.55,
  3.7, 2.6, 1.5, 0.62, 0.18, 0, 0, 0,
];
const actualKw = [
  0, 0, 0, 0, 0, 0.28, 0.88, 1.72, 2.62, 3.52, 4.2, 4.78, 4.93, 4.88, 4.62,
  4.02, 3.12, 2.02, 1.04, 0.38, 0.08, 0, 0, 0,
];

export const forecastMock: ForecastResponse = {
  plant_id: "dka_01",
  date: isoDateOffset(0),
  next_24h_energy_kwh: 44.2,
  peak_power_kw: 5.0,
  forecast: predictedKw.map((predicted, hour) => ({
    hour,
    predicted_kw: predicted,
    clear_sky_kw: clearSkyKw[hour],
    actual_kw: actualKw[hour],
    raw_model_kw: hour === 12 ? 5.35 : predicted,
    guardrail_activated: hour === 12,
  })),
};
