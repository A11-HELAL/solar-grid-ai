import type { PlantSummaryResponse } from "../api/types";
import { minutesAgo } from "../utils/format";

export const plantSummaryMock: PlantSummaryResponse = {
  plant_id: "dka_01",
  status: "ONLINE",
  current_power_kw: 4.2,
  next_24h_energy_kwh: 44.2,
  peak_power_kw: 5.0,
  current_soiling_loss_pct: 3.5,
  current_pr_tc: 0.963,
  efficiency_pr_pct: 96.3,
  avg_irradiance_wm2: 912,
  avg_temp_c: 34.8,
  operational_pct: 98.7,
  updated_at_utc: minutesAgo(2),
  validation_flags: [],
  power_delta_pct: 6.2,
  energy_delta_pct: 4.8,
  soiling_delta_pct: -0.7,
};
