import type {
  MetamorphicResponse,
  MetamorphicTest,
  ModelMetric,
  ModelMetricsResponse,
  PhysicsResult,
} from "../api/types";
import { get } from "../api/client";
import { METAMORPHIC_CATALOG, MODEL_NAMES, PASS_RATE_THRESHOLD } from "../constants";
import { metamorphicMock, modelMetricsMock } from "../mocks";
import { toFiniteNumber } from "../utils/format";

type JsonRecord = Record<string, unknown>;
const asRecord = (v: unknown): JsonRecord | null =>
  typeof v === "object" && v !== null && !Array.isArray(v) ? (v as JsonRecord) : null;
const asArray = (v: unknown): unknown[] => {
  if (Array.isArray(v)) return v;
  const r = asRecord(v);
  if (!r) return [];
  for (const k of ["models", "records", "data", "items", "tests", "results"]) if (Array.isArray(r[k])) return r[k] as unknown[];
  const d = asRecord(r.data);
  if (d) for (const k of ["models", "records", "items", "tests", "results"]) if (Array.isArray(d[k])) return d[k] as unknown[];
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
  if (typeof v === "string") return ["true", "yes", "1", "active"].includes(v.trim().toLowerCase());
  return false;
};

function normalizeModelMetric(item: unknown, index: number): ModelMetric | null {
  const r = asRecord(item);
  if (!r) return null;
  const model_id = (text(pick(r, "model_id", "id", "model")) ?? `M${index}`).toUpperCase();
  const nmae_pct = toFiniteNumber(pick(r, "nmae_pct", "nmae"));
  const rmse_kw = toFiniteNumber(pick(r, "rmse_kw", "rmse"));
  const skill_score = toFiniteNumber(pick(r, "skill_score", "skill"));
  if (nmae_pct === undefined || rmse_kw === undefined || skill_score === undefined) return null;
  return {
    model_id,
    name: text(pick(r, "name", "model_name")) ?? MODEL_NAMES[model_id] ?? model_id,
    nmae_pct,
    rmse_kw,
    skill_score,
    active_is: bool(pick(r, "active_is", "is_active", "active", "selected")),
  };
}

function normalizeModelMetrics(payload: unknown): ModelMetricsResponse | null {
  const models = asArray(payload).map(normalizeModelMetric).filter((m): m is ModelMetric => m !== null);
  if (!models.length) return null;
  const root = asRecord(payload);
  const data = root ? asRecord(root.data) ?? root : null;
  return {
    models,
    evaluation_timestamp_utc: text(pick(data ?? {}, "evaluation_timestamp_utc", "evaluated_at_utc", "updated_at_utc", "last_evaluation_utc")),
  };
}

function normalizeResult(v: unknown): PhysicsResult {
  const result = typeof v === "boolean" ? (v ? "PASS" : "FAIL") : String(v ?? "").trim().toUpperCase();
  if (["PASS", "PASSED", "TRUE", "OK", "SUCCESS"].includes(result)) return "PASS";
  if (["FAIL", "FAILED", "FALSE", "ERROR"].includes(result)) return "FAIL";
  return "UNAVAILABLE";
}

function normalizeMetamorphicTest(item: unknown, index: number): MetamorphicTest | null {
  const r = asRecord(item);
  if (!r) return null;
  const test_id = (text(pick(r, "test_id", "mr_id", "id", "relation_id")) ?? `MR${index + 1}`).toUpperCase();
  const catalog = METAMORPHIC_CATALOG[test_id];
  return {
    test_id,
    test_name: text(pick(r, "test_name", "name", "title", "relation_name")) ?? catalog?.name ?? test_id,
    physics_description: text(pick(r, "physics_description", "description", "relation", "detail", "expected_property")) ?? catalog?.description ?? "Physical consistency validation for the active forecasting model.",
    test_result: normalizeResult(pick(r, "test_result", "result", "status", "passed", "outcome")),
    success_pct: toFiniteNumber(pick(r, "success_pct", "success_percentage", "success_rate_pct", "pass_rate_pct")),
  };
}

function normalizeMetamorphic(payload: unknown): MetamorphicResponse | null {
  const tests = asArray(payload).map(normalizeMetamorphicTest).filter((t): t is MetamorphicTest => t !== null);
  if (!tests.length) return null;
  const root = asRecord(payload);
  const data = root ? asRecord(root.data) ?? root : null;
  const explicit = toFiniteNumber(pick(data ?? {}, "pass_rate_pct", "overall_pass_rate_pct", "pass_rate"));
  const withSuccess = tests.filter((t) => t.success_pct !== undefined);
  const resolved = tests.filter((t) => t.test_result !== "UNAVAILABLE");
  const computed = withSuccess.length
    ? withSuccess.reduce((sum, t) => sum + (t.success_pct ?? 0), 0) / withSuccess.length
    : resolved.length
      ? (resolved.filter((t) => t.test_result === "PASS").length / resolved.length) * 100
      : undefined;
  return {
    tests,
    pass_rate_pct: explicit ?? (computed !== undefined ? Number(computed.toFixed(1)) : undefined),
    threshold_pct: toFiniteNumber(pick(data ?? {}, "threshold_pct", "acceptance_threshold_pct")) ?? PASS_RATE_THRESHOLD,
    total_tests: toFiniteNumber(pick(data ?? {}, "total_tests", "tests_total")) ?? tests.length,
    evaluation_timestamp_utc: text(pick(data ?? {}, "evaluation_timestamp_utc", "evaluated_at_utc", "updated_at_utc", "last_evaluation_utc")),
  };
}

export function getModelMetrics() {
  return get<ModelMetricsResponse>("/api/v1/models/metrics", modelMetricsMock, { normalize: normalizeModelMetrics });
}
export function getMetamorphicTests() {
  return get<MetamorphicResponse>("/api/v1/models/metamorphic", metamorphicMock, { normalize: normalizeMetamorphic });
}
