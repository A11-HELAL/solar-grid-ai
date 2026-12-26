"""Scheduled batch jobs: replay_job, soiling_job, and forecast_job."""

import json
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import xgboost as xgb


from solar_core.features import FEATURE_COLUMNS, build_features

from api.mock_data import (
    get_measurements,
    validate_measurement_batch,
    
)
from solar_core.config import load_plant_config
from solar_core.soiling import analyze_plant_soiling
from solar_core.validator import apply_guardrails
from worker.db_connection import get_connection

SOILING_WINDOW_DAYS = 60
PLANT_CONFIG_PATH = Path(__file__).resolve().parent.parent / "plant_config.yaml"
MODEL_DIR = Path(__file__).resolve().parent.parent / "models" / "ACTIVE"

# Alert contract between worker and API. Only soiling_watch is confirmed
# from api/mock_data.py; the other two names are proposed and need team approval.
ALERT_FAULT = ("fault_suspect", "CRITICAL")
ALERT_SOILING_CLEAN = ("soiling_clean", "CRITICAL")
ALERT_SOILING_WATCH = ("soiling_watch", "WARNING")


def load_active_model():
    """Load the ACTIVE XGBoost model and metadata, or return None if absent."""
    model_path = MODEL_DIR / "model.json"
    metadata_path = MODEL_DIR / "metadata.json"

    if not model_path.exists() or not metadata_path.exists():
        return None

    booster = xgb.Booster()
    booster.load_model(str(model_path))
    metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    return booster, metadata


def replay_job(target_date: date, plant_id: str = "dka_01") -> None:
    """Replay historical day into database measurements table (idempotent upsert)."""

    records = get_measurements(
        plant_id=plant_id,
        target_date=target_date
    )

    validation_result = validate_measurement_batch(records)

    rows = [
        (
            plant_id,
            record.ts_utc,
            record.poa_wm2,
            record.temp_module_c,
            record.power_kw,
            record.quality_flag,
        )
        for record in records
    ]

    upsert_sql = """
        INSERT INTO measurements
            (plant_id, ts_utc, poa_wm2, temp_module_c, power_kw, quality_flag)
        VALUES (%s, %s, %s, %s, %s, %s)
        ON CONFLICT (plant_id, ts_utc) DO UPDATE SET
            poa_wm2       = EXCLUDED.poa_wm2,
            temp_module_c = EXCLUDED.temp_module_c,
            power_kw      = EXCLUDED.power_kw,
            quality_flag  = EXCLUDED.quality_flag
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(upsert_sql, rows)

    print(
        f"Replay completed: {validation_result.records_received} records "
        f"for plant {plant_id} on {target_date} "
        f"({len(rows)} rows written)"
    )


def soiling_job(target_date: date, plant_id: str = "dka_01") -> None:
    """Analyze a 60-day hourly telemetry window ending on target_date."""

    window_start = target_date - timedelta(days=SOILING_WINDOW_DAYS - 1)

    query = """
        SELECT ts_utc, power_kw, poa_wm2, temp_air_c, wind_speed_ms, quality_flag
        FROM measurements
        WHERE plant_id = %s
          AND ts_utc >= %s::date
          AND ts_utc < (%s::date + 1)
        ORDER BY ts_utc
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(query, (plant_id, window_start, target_date))
            columns = [desc.name for desc in cur.description]
            rows = cur.fetchall()

    if not rows:
        print(f"Soiling skipped for plant {plant_id}: no telemetry in window.")
        return

    hourly_df = pd.DataFrame(rows, columns=columns)
    config = load_plant_config(PLANT_CONFIG_PATH)
    result = analyze_plant_soiling(hourly_df, config)
    

    ready = result[result["is_baseline_ready"]]
    print(f"Soiling analysis for plant {plant_id} ending {target_date}")
    print(f"Hourly rows: {len(hourly_df)}, daily rows: {len(result)}")
    print(f"Baseline-ready days: {len(ready)}")

    if ready.empty:
        print("Cold start: baseline not ready, nothing to write.")
        return

    def _clean(value):
        """Convert NaN/NA to None so PostgreSQL stores NULL."""
        return None if pd.isna(value) else float(value)

    rows = [
        (
            plant_id,
            row.date_utc,
            _clean(row.pr_tc),
            _clean(row.pr_smooth),
            _clean(row.ref_pr),
            float(row.soiling_loss_pct),
            row.status,
            bool(row.is_recovery_event),
            row.event,
        )
        for row in ready.itertuples(index=False)
    ]

    upsert_sql = """
        INSERT INTO plant_health_daily
            (plant_id, date_utc, pr_tc, pr_smooth, ref_pr,
             soiling_loss_pct, status, is_recovery_event, event)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (plant_id, date_utc) DO UPDATE SET
            pr_tc             = EXCLUDED.pr_tc,
            pr_smooth         = EXCLUDED.pr_smooth,
            ref_pr            = EXCLUDED.ref_pr,
            soiling_loss_pct  = EXCLUDED.soiling_loss_pct,
            status            = EXCLUDED.status,
            is_recovery_event = EXCLUDED.is_recovery_event,
            event             = EXCLUDED.event
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(upsert_sql, rows)

    print(f"Wrote {len(rows)} rows to plant_health_daily.")
    last_day = ready.iloc[-1]
    alert = None

    if last_day["event"] == "fault_suspect":
        alert = ALERT_FAULT
        message = f"Electrical fault suspected on {last_day['date_utc']}."
    elif last_day["status"] == "CLEAN":
        alert = ALERT_SOILING_CLEAN
        message = (
            f"Cleaning required: soiling loss "
            f"{last_day['soiling_loss_pct']:.1f}% on {last_day['date_utc']}."
        )
    elif last_day["status"] == "WATCH":
        alert = ALERT_SOILING_WATCH
        message = (
            f"Soiling watch: loss {last_day['soiling_loss_pct']:.1f}% "
            f"on {last_day['date_utc']}."
        )

    if alert is None:
        print("No alert raised.")
        return

    rule_type, severity = alert
    alert_ts = pd.Timestamp(last_day["date_utc"], tz="UTC").to_pydatetime()

    alert_sql = """
        INSERT INTO alerts (plant_id, ts_utc, rule_type, severity, message)
        SELECT %s, %s, %s, %s, %s
        WHERE NOT EXISTS (
            SELECT 1 FROM alerts
            WHERE plant_id = %s AND ts_utc = %s AND rule_type = %s
        )
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                alert_sql,
                (plant_id, alert_ts, rule_type, severity, message,
                 plant_id, alert_ts, rule_type),
            )
            inserted = cur.rowcount

    print(f"Alert {rule_type}/{severity}: {'inserted' if inserted else 'already exists'}.")
    


def forecast_job(as_of_date: date, plant_id: str = "dka_01") -> None:
    """Generate the 24-hour day-ahead forecast and upsert it into predictions."""

    loaded = load_active_model()
    if loaded is None:
        print(f"Forecast skipped for plant {plant_id}: no ACTIVE model found.")
        return
    booster, metadata = loaded
    # ASSUMPTION: metadata.json has a "model_version" field (max 32 chars).
    model_version = str(metadata.get("model_version", "unknown"))[:32]

    target_day = as_of_date + timedelta(days=1)
    issued_cutoff = pd.Timestamp(as_of_date, tz="UTC") + pd.Timedelta(days=1)

    weather_query = """
        SELECT ts_utc, ghi_wm2, dni_wm2, dhi_wm2, temp_air_c,
               wind_speed_ms, cloud_cover_pct
        FROM weather_forecast
        WHERE plant_id = %s
          AND issued_at = (
              SELECT MAX(issued_at) FROM weather_forecast
              WHERE plant_id = %s AND issued_at < %s
          )
          AND ts_utc >= %s::date
          AND ts_utc < (%s::date + 1)
        ORDER BY ts_utc
    """
    soiling_query = """
        SELECT soiling_loss_pct
        FROM plant_health_daily
        WHERE plant_id = %s AND date_utc <= %s
        ORDER BY date_utc DESC
        LIMIT 1
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                weather_query,
                (plant_id, plant_id, issued_cutoff, target_day, target_day),
            )
            weather_columns = [desc.name for desc in cur.description]
            weather_rows = cur.fetchall()

            cur.execute(soiling_query, (plant_id, as_of_date))
            soiling_row = cur.fetchone()

            cur.execute(
                "SELECT MAX(issued_at) FROM weather_forecast "
                "WHERE plant_id = %s AND issued_at < %s",
                (plant_id, issued_cutoff),
            )
            issued_at = cur.fetchone()[0]

    if not weather_rows:
        print(f"Forecast skipped for plant {plant_id}: no weather forecast available.")
        return

    if soiling_row is None:
        soiling_loss_pct = 0.0
        validation_flags = "soiling_unavailable"
    else:
        soiling_loss_pct = float(soiling_row[0])
        validation_flags = None

    config = load_plant_config(PLANT_CONFIG_PATH)

    weather_df = pd.DataFrame(weather_rows, columns=weather_columns).rename(
        columns={"cloud_cover_pct": "cloud_cover", "wind_speed_ms": "wind_ms"}
    )
    features = build_features(weather_df, config)

    # ASSUMPTION: the model takes the 16 FEATURE_COLUMNS in this exact order.
    dmatrix = xgb.DMatrix(features[list(FEATURE_COLUMNS)], feature_names=list(FEATURE_COLUMNS))
    ratios = booster.predict(dmatrix)

    derate = 1.0 - soiling_loss_pct / 100.0
    core_version = "1.1.0"
    rows = []

    for ts, ratio, clear_pu, cloud in zip(
        features.index, ratios, features["clear_sky_pu"], features["cloud_cover"]
    ):
        clear_sky_kw = float(clear_pu) * config.capacity_kwp
        raw_pred_kw = float(ratio) * clear_sky_kw
        derated_kw = raw_pred_kw * derate

        guard = apply_guardrails(
            derated_kw,
            clear_sky_kw,
            bool(clear_pu == 0.0),
            config.inverter_ac_cap_kw,
            config.capacity_kwp,
            cloud_cover=float(cloud),
        )

        rows.append((
            plant_id,
            ts.to_pydatetime(),
            issued_at,
            clear_sky_kw,
            raw_pred_kw,
            guard.final_kw,
            validation_flags,
            model_version,
            core_version,
            guard.guardrail_activated,
            guard.rule_hit,
            guard.fallback_used,
        ))

    upsert_sql = """
        INSERT INTO predictions
            (plant_id, ts_utc, issued_at, clear_sky_kw, raw_pred_kw,
             validated_pred_kw, validation_flags, model_version, core_version,
             guardrail_activated, rule_hit, fallback_used)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (plant_id, ts_utc, issued_at, model_version) DO UPDATE SET
            clear_sky_kw        = EXCLUDED.clear_sky_kw,
            raw_pred_kw         = EXCLUDED.raw_pred_kw,
            validated_pred_kw   = EXCLUDED.validated_pred_kw,
            validation_flags    = EXCLUDED.validation_flags,
            core_version        = EXCLUDED.core_version,
            guardrail_activated = EXCLUDED.guardrail_activated,
            rule_hit            = EXCLUDED.rule_hit,
            fallback_used       = EXCLUDED.fallback_used
    """

    with get_connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(upsert_sql, rows)

    print(
        f"Forecast written for plant {plant_id}: {len(rows)} rows for {target_day} "
        f"(soiling {soiling_loss_pct:.1f}%, model {model_version})."
    )