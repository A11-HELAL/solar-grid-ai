export interface HealthResponse {
  status: string;
  version: string;
  mock_mode?: boolean;
}

export interface Plant {
  plant_id: string;
  name: string;
  capacity_kwp: number;
  inverter_max_kw: number;
  location?: string;
}

export type PlantsResponse = Plant[];

export interface PlantSummaryResponse {
  plant_id?: string;
  status?: string;
  current_power_kw?: number;
  next_24h_energy_kwh?: number;
  peak_power_kw?: number;
  current_soiling_loss_pct?: number;
  current_pr_tc?: number;
  efficiency_pr_pct?: number;
  avg_irradiance_wm2?: number;
  avg_temp_c?: number;
  operational_pct?: number;
  updated_at_utc?: string;
  validation_flags?: string[];
  power_delta_pct?: number;
  energy_delta_pct?: number;
  soiling_delta_pct?: number;
}

export interface ForecastRecord {
  hour: number;
  predicted_kw: number;
  raw_model_kw?: number;
  clear_sky_kw: number;
  actual_kw?: number;
  guardrail_activated?: boolean;
}

export interface ForecastResponse {
  plant_id: string;
  date: string;
  forecast: ForecastRecord[];
  next_24h_energy_kwh?: number;
  peak_power_kw?: number;
}

export interface Measurement {
  ts_utc: string;
  power_kw?: number;
  poa_wm2?: number;
  temp_module_c?: number;
  quality_flag: string;
}

export type MeasurementsResponse = Measurement[];

export interface SoilingRecord {
  date_utc: string;
  pr_tc?: number;
  pr_smooth?: number;
  soiling_loss_pct: number;
  is_recovery_event?: boolean;
  status?: string;
}

export type SoilingResponse = SoilingRecord[];

export interface Alert {
  alert_id: string;
  alert_type: string;
  severity: string;
  message: string;
  created_at_utc: string;
  status: string;
}

export type AlertsResponse = Alert[];

export interface ModelMetric {
  model_id: string;
  name: string;
  nmae_pct: number;
  rmse_kw: number;
  skill_score: number;
  active_is: boolean;
}

export interface ModelMetricsResponse {
  models: ModelMetric[];
  evaluation_timestamp_utc?: string;
}

export type PhysicsResult = "PASS" | "FAIL" | "UNAVAILABLE";

export interface MetamorphicTest {
  test_id: string;
  test_name: string;
  physics_description: string;
  test_result: PhysicsResult;
  success_pct?: number;
}

export interface MetamorphicResponse {
  tests: MetamorphicTest[];
  pass_rate_pct?: number;
  threshold_pct?: number;
  total_tests?: number;
  evaluation_timestamp_utc?: string;
}
