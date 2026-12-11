-- Solar-Grid AI v1.1 - Room 4 relational schema (PostgreSQL 16)
-- Temporal columns are TIMESTAMPTZ and always written explicitly by callers.

CREATE TABLE IF NOT EXISTS plants (
    plant_id            VARCHAR(32)      NOT NULL,
    name                TEXT             NOT NULL,
    lat                 DOUBLE PRECISION NOT NULL,
    lon                 DOUBLE PRECISION NOT NULL,
    elevation_m         DOUBLE PRECISION NOT NULL,
    tz                  VARCHAR(64)      NOT NULL,
    capacity_kwp        DOUBLE PRECISION NOT NULL,
    inverter_ac_cap_kw  DOUBLE PRECISION NOT NULL,
    tilt_deg            DOUBLE PRECISION NOT NULL,
    azimuth_deg         DOUBLE PRECISION NOT NULL,
    gamma               DOUBLE PRECISION NOT NULL,
    calibration_factor  DOUBLE PRECISION NOT NULL,
    ref_temp_c          DOUBLE PRECISION NOT NULL,
    night_threshold_kw  DOUBLE PRECISION NOT NULL,
    CONSTRAINT pk_plants PRIMARY KEY (plant_id),
    CONSTRAINT ck_plants_capacity_kwp CHECK (capacity_kwp > 0),
    CONSTRAINT ck_plants_inverter_ac_cap_kw CHECK (inverter_ac_cap_kw > 0),
    CONSTRAINT ck_plants_capacity_exceeds_inverter CHECK (capacity_kwp > inverter_ac_cap_kw),
    CONSTRAINT ck_plants_tilt_deg CHECK (tilt_deg BETWEEN 0 AND 90),
    CONSTRAINT ck_plants_azimuth_deg CHECK (azimuth_deg >= 0 AND azimuth_deg < 360)
);

CREATE TABLE IF NOT EXISTS measurements (
    plant_id        VARCHAR(32)      NOT NULL,
    ts_utc          TIMESTAMPTZ      NOT NULL,
    ghi_wm2         DOUBLE PRECISION,
    poa_wm2         DOUBLE PRECISION,
    temp_air_c      DOUBLE PRECISION,
    temp_module_c   DOUBLE PRECISION,
    wind_speed_ms   DOUBLE PRECISION,
    power_kw        DOUBLE PRECISION,
    quality_flag    VARCHAR(32)      NOT NULL,
    CONSTRAINT pk_measurements PRIMARY KEY (plant_id, ts_utc),
    CONSTRAINT fk_measurements_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_measurements_quality_flag CHECK (
        quality_flag IN ('ok', 'interpolated', 'missing', 'fault_suspect', 'out_of_range')
    )
);

CREATE TABLE IF NOT EXISTS weather_forecast (
    plant_id         VARCHAR(32)      NOT NULL,
    issued_at        TIMESTAMPTZ      NOT NULL,
    ts_utc           TIMESTAMPTZ      NOT NULL,
    ghi_wm2          DOUBLE PRECISION NOT NULL,
    dni_wm2          DOUBLE PRECISION NOT NULL,
    dhi_wm2          DOUBLE PRECISION NOT NULL,
    poa_wm2          DOUBLE PRECISION,
    temp_air_c       DOUBLE PRECISION NOT NULL,
    wind_speed_ms    DOUBLE PRECISION NOT NULL,
    cloud_cover_pct  DOUBLE PRECISION NOT NULL,
    CONSTRAINT pk_weather_forecast PRIMARY KEY (plant_id, issued_at, ts_utc),
    CONSTRAINT fk_weather_forecast_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_weather_forecast_cloud_cover_pct CHECK (cloud_cover_pct BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS predictions (
    plant_id           VARCHAR(32)      NOT NULL,
    ts_utc             TIMESTAMPTZ      NOT NULL,
    issued_at          TIMESTAMPTZ      NOT NULL,
    clear_sky_kw       DOUBLE PRECISION NOT NULL,
    raw_pred_kw        DOUBLE PRECISION NOT NULL,
    validated_pred_kw  DOUBLE PRECISION NOT NULL,
    validation_flags   TEXT,
    model_version      VARCHAR(32)      NOT NULL,
    core_version       TEXT             NOT NULL,
    guardrail_activated BOOLEAN         NOT NULL DEFAULT FALSE,
    rule_hit           TEXT,
    fallback_used      BOOLEAN          NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_predictions PRIMARY KEY (plant_id, ts_utc, issued_at, model_version),
    CONSTRAINT fk_predictions_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_predictions_clear_sky_kw CHECK (clear_sky_kw >= 0),
    CONSTRAINT ck_predictions_validated_pred_kw CHECK (validated_pred_kw >= 0)
);

CREATE TABLE IF NOT EXISTS plant_health_daily (
    plant_id           VARCHAR(32)      NOT NULL,
    date_utc           DATE             NOT NULL,
    pr_tc              DOUBLE PRECISION,
    pr_smooth          DOUBLE PRECISION,
    ref_pr             DOUBLE PRECISION,
    soiling_loss_pct   DOUBLE PRECISION NOT NULL,
    status             VARCHAR(32)      NOT NULL,
    is_recovery_event  BOOLEAN          NOT NULL DEFAULT FALSE,
    event              TEXT,
    CONSTRAINT pk_plant_health_daily PRIMARY KEY (plant_id, date_utc),
    CONSTRAINT fk_plant_health_daily_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_plant_health_daily_soiling_loss_pct CHECK (soiling_loss_pct BETWEEN 0 AND 100),
    CONSTRAINT ck_plant_health_daily_status CHECK (
        status IN ('OK', 'WATCH', 'CLEAN')
    )
);

CREATE TABLE IF NOT EXISTS alerts (
    id              SERIAL           NOT NULL,
    plant_id        VARCHAR(32)      NOT NULL,
    ts_utc          TIMESTAMPTZ      NOT NULL,
    rule_type       TEXT             NOT NULL,
    severity        VARCHAR(32)      NOT NULL,
    message         TEXT             NOT NULL,
    acknowledged    BOOLEAN          NOT NULL DEFAULT FALSE,
    CONSTRAINT pk_alerts PRIMARY KEY (id),
    CONSTRAINT fk_alerts_plant FOREIGN KEY (plant_id) REFERENCES plants (plant_id),
    CONSTRAINT ck_alerts_severity CHECK (severity IN ('INFO', 'WARNING', 'CRITICAL'))
);

CREATE INDEX IF NOT EXISTS idx_measurements_ts_utc ON measurements (ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_weather_forecast_ts_utc ON weather_forecast (ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_predictions_ts_utc ON predictions (ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_plant_health_daily_date_utc ON plant_health_daily (date_utc DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_plant_created ON alerts (plant_id, ts_utc DESC);
CREATE INDEX IF NOT EXISTS idx_alerts_unacknowledged ON alerts (plant_id, ts_utc DESC)
    WHERE acknowledged = FALSE;
