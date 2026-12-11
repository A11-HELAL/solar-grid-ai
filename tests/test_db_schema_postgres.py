from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo

try:
    import psycopg
    from psycopg.errors import CheckViolation
except ImportError:
    psycopg = None

import pytest
import yaml

from solar_core.config import load_plant_config


DATABASE_URL = os.getenv("DATABASE_URL")
if not DATABASE_URL or psycopg is None:
    message = "DATABASE_URL and psycopg are required for PostgreSQL schema tests"
    if os.getenv("REQUIRE_DB_TESTS") == "1":
        pytest.fail(message)
    pytestmark = pytest.mark.skip(reason=message)


@pytest.fixture
def db_connection() -> Iterator[Any]:
    if not DATABASE_URL:
        pytest.skip("DATABASE_URL is not configured")
    conn = psycopg.connect(DATABASE_URL, autocommit=True, connect_timeout=5)
    schema = f"t_{uuid.uuid4().hex[:12]}"
    try:
        conn.execute(f'CREATE SCHEMA "{schema}"')
        conn.execute(f'SET search_path TO "{schema}"')
        yield conn
    finally:
        conn.execute(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE')
        conn.close()


def apply_sql(conn: Any, path: Path) -> None:
    conn.execute(path.read_text(encoding="utf-8"))


def _paths(repo_root: Path) -> tuple[Path, Path]:
    init_dir = repo_root / "db" / "init"
    return init_dir / "01_schema.sql", init_dir / "02_seed.sql"


def _plant(conn: Any, plant_id: str = "dka_01") -> None:
    conn.execute(
        "INSERT INTO plants (plant_id, name, lat, lon, elevation_m, tz, capacity_kwp, "
        "inverter_ac_cap_kw, tilt_deg, azimuth_deg, gamma, calibration_factor, ref_temp_c, "
        "night_threshold_kw) VALUES (%s, %s, -23.7, 133.8, 545, 'Australia/Darwin', "
        "5.4, 5, 20, 0, -0.004, 0.92, 25, 0.1)",
        (plant_id, "Test plant"),
    )


def _base(repo_root: Path, conn: Any, seed: bool = True) -> None:
    schema, seed_path = _paths(repo_root)
    apply_sql(conn, schema)
    if seed:
        apply_sql(conn, seed_path)


def _insert_measurement(conn: Any, plant_id: str = "dka_01", ts: datetime | None = None, flag: str = "ok") -> None:
    conn.execute(
        "INSERT INTO measurements (plant_id, ts_utc, ghi_wm2, poa_wm2, temp_air_c, "
        "wind_speed_ms, temp_module_c, power_kw, quality_flag) VALUES (%s, %s, 1, 1, 20, 2, 25, 1, %s)",
        (plant_id, ts or datetime(2024, 6, 1, tzinfo=timezone.utc), flag),
    )


def test_loads_expected_tables_and_is_idempotent(repo_root: Path, db_connection: Any) -> None:
    schema, seed = _paths(repo_root)
    apply_sql(db_connection, schema)
    apply_sql(db_connection, seed)
    apply_sql(db_connection, schema)
    apply_sql(db_connection, schema)
    apply_sql(db_connection, seed)
    tables = {
        row[0]
        for row in db_connection.execute(
            "SELECT table_name FROM information_schema.tables WHERE table_schema = current_schema()"
        ).fetchall()
    }
    assert tables == {"plants", "measurements", "weather_forecast", "predictions", "plant_health_daily", "alerts"}
    assert db_connection.execute("SELECT count(*) FROM plants").fetchone()[0] == 1


def test_column_inventory_types_nullability_and_keys(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    expected: dict[str, dict[str, str]] = {
        "plants": {"plant_id": "character varying", "name": "text", "lat": "double precision", "lon": "double precision", "elevation_m": "double precision", "tz": "character varying", "capacity_kwp": "double precision", "inverter_ac_cap_kw": "double precision", "tilt_deg": "double precision", "azimuth_deg": "double precision", "gamma": "double precision", "calibration_factor": "double precision", "ref_temp_c": "double precision", "night_threshold_kw": "double precision"},
        "measurements": {"plant_id": "character varying", "ts_utc": "timestamp with time zone", "ghi_wm2": "double precision", "poa_wm2": "double precision", "temp_air_c": "double precision", "temp_module_c": "double precision", "wind_speed_ms": "double precision", "power_kw": "double precision", "quality_flag": "character varying"},
        "weather_forecast": {"plant_id": "character varying", "issued_at": "timestamp with time zone", "ts_utc": "timestamp with time zone", "ghi_wm2": "double precision", "dni_wm2": "double precision", "dhi_wm2": "double precision", "poa_wm2": "double precision", "temp_air_c": "double precision", "wind_speed_ms": "double precision", "cloud_cover_pct": "double precision"},
        "predictions": {"plant_id": "character varying", "ts_utc": "timestamp with time zone", "issued_at": "timestamp with time zone", "clear_sky_kw": "double precision", "raw_pred_kw": "double precision", "validated_pred_kw": "double precision", "validation_flags": "text", "model_version": "character varying", "core_version": "text", "guardrail_activated": "boolean", "rule_hit": "text", "fallback_used": "boolean"},
        "plant_health_daily": {"plant_id": "character varying", "date_utc": "date", "pr_tc": "double precision", "pr_smooth": "double precision", "ref_pr": "double precision", "soiling_loss_pct": "double precision", "status": "character varying", "is_recovery_event": "boolean", "event": "text"},
        "alerts": {"id": "integer", "plant_id": "character varying", "ts_utc": "timestamp with time zone", "rule_type": "text", "severity": "character varying", "message": "text", "acknowledged": "boolean"},
    }
    actual: dict[str, dict[str, str]] = {}
    nullables: dict[str, set[str]] = {}
    for table, column, data_type, nullable in db_connection.execute(
        "SELECT table_name, column_name, data_type, is_nullable FROM information_schema.columns "
        "WHERE table_schema = current_schema()"
    ).fetchall():
        actual.setdefault(table, {})[column] = data_type
        if nullable == "YES":
            nullables.setdefault(table, set()).add(column)
    assert actual == expected
    assert nullables == {
        "measurements": {"ghi_wm2", "poa_wm2", "temp_air_c", "temp_module_c", "wind_speed_ms", "power_kw"},
        "weather_forecast": {"poa_wm2"},
        "predictions": {"validation_flags", "rule_hit"},
        "plant_health_daily": {"pr_tc", "pr_smooth", "ref_pr", "event"},
    }
    assert not any(value == "timestamp without time zone" for cols in actual.values() for value in cols.values())
    primary_keys = {"plants": ("plant_id",), "measurements": ("plant_id", "ts_utc"), "weather_forecast": ("plant_id", "issued_at", "ts_utc"), "predictions": ("plant_id", "ts_utc", "issued_at", "model_version"), "plant_health_daily": ("plant_id", "date_utc"), "alerts": ("id",)}
    for table, columns in primary_keys.items():
        actual_pk = tuple(row[0] for row in db_connection.execute(
            "SELECT kcu.column_name FROM information_schema.table_constraints tc "
            "JOIN information_schema.key_column_usage kcu USING (constraint_catalog, constraint_schema, constraint_name, table_name) "
            "WHERE tc.constraint_type = 'PRIMARY KEY' AND tc.table_schema = current_schema() "
            "AND tc.table_name = %s ORDER BY kcu.ordinal_position", (table,)
        ).fetchall())
        assert actual_pk == columns


def test_foreign_keys_checks_and_nullability(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    failing = [
        "INSERT INTO measurements (plant_id, ts_utc, quality_flag) VALUES ('unknown', '2024-01-01T00:00:00Z', 'ok')",
        "INSERT INTO weather_forecast (plant_id, issued_at, ts_utc, ghi_wm2, dni_wm2, dhi_wm2, temp_air_c, wind_speed_ms, cloud_cover_pct) VALUES ('unknown', '2024-01-01T00:00:00Z', '2024-01-01T00:00:00Z', 0, 0, 0, 20, 0, 0)",
        "INSERT INTO predictions (plant_id, ts_utc, issued_at, clear_sky_kw, raw_pred_kw, validated_pred_kw, model_version, core_version) VALUES ('unknown', '2024-01-01T00:00:00Z', '2024-01-01T00:00:00Z', 0, 0, 0, 'm1', 'c1')",
        "INSERT INTO plant_health_daily (plant_id, date_utc, pr_tc, soiling_loss_pct, status) VALUES ('unknown', '2024-01-01', 0, 0, 'OK')",
        "INSERT INTO alerts (plant_id, ts_utc, rule_type, severity, message) VALUES ('unknown', '2024-01-01T00:00:00Z', 'FAULT', 'INFO', 'x')",
    ]
    for statement in failing:
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            db_connection.execute(statement)
    with pytest.raises(psycopg.errors.NotNullViolation):
        db_connection.execute("INSERT INTO measurements (plant_id, ts_utc) VALUES ('dka_01', '2024-01-01T00:00:00Z')")
    with pytest.raises(psycopg.errors.NotNullViolation):
        db_connection.execute("INSERT INTO predictions (plant_id, ts_utc, issued_at, clear_sky_kw, validated_pred_kw, model_version, core_version) VALUES ('dka_01', '2024-01-01T00:00:00Z', '2024-01-01T00:00:00Z', 0, 0, 'm1', 'c1')")
    with pytest.raises(psycopg.errors.NotNullViolation):
        db_connection.execute("INSERT INTO alerts (plant_id, rule_type, severity, message) VALUES ('dka_01', 'FAULT', 'INFO', 'x')")
    with pytest.raises(psycopg.errors.NotNullViolation):
        db_connection.execute("INSERT INTO weather_forecast (plant_id, issued_at, ts_utc, ghi_wm2, dni_wm2, dhi_wm2, temp_air_c, wind_speed_ms) VALUES ('dka_01', '2024-01-01T00:00:00Z', '2024-01-01T00:00:00Z', 0, 0, 0, 20, 0)")
    db_connection.execute("INSERT INTO measurements (plant_id, ts_utc, quality_flag) VALUES ('dka_01', '2024-01-02T00:00:00Z', 'missing')")
    assert db_connection.execute("SELECT ghi_wm2, poa_wm2, temp_air_c, temp_module_c, wind_speed_ms, power_kw FROM measurements WHERE ts_utc = '2024-01-02T00:00:00Z'").fetchone() == (None, None, None, None, None, None)


def test_quality_flags_and_domain_constraints(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    for index, flag in enumerate(("ok", "interpolated", "missing", "fault_suspect", "out_of_range")):
        _insert_measurement(db_connection, ts=datetime(2024, 6, 1, index, tzinfo=timezone.utc), flag=flag)
    for flag in ("night", "bogus"):
        with pytest.raises(psycopg.errors.CheckViolation):
            _insert_measurement(db_connection, ts=datetime(2024, 6, 2, tzinfo=timezone.utc), flag=flag)
    bad_plants = [
        {"tilt_deg": -0.1}, {"tilt_deg": 90.1}, {"azimuth_deg": -0.1},
        {"azimuth_deg": 360}, {"capacity_kwp": 0}, {"inverter_ac_cap_kw": 0},
        {"capacity_kwp": 5.0, "inverter_ac_cap_kw": 5.0},
    ]
    for index, overrides in enumerate(bad_plants):
        values = {"capacity_kwp": 5.4, "inverter_ac_cap_kw": 5.0, "tilt_deg": 20.0, "azimuth_deg": 0.0}
        values.update(overrides)
        with pytest.raises(psycopg.errors.CheckViolation):
            db_connection.execute(
                "INSERT INTO plants (plant_id,name,lat,lon,elevation_m,tz,capacity_kwp,inverter_ac_cap_kw,tilt_deg,azimuth_deg,gamma,calibration_factor,ref_temp_c,night_threshold_kw) VALUES (%s,'x',0,0,0,'UTC',%s,%s,%s,%s,-0.004,0.92,25,0.1)",
                (f"bad{index}", values["capacity_kwp"], values["inverter_ac_cap_kw"], values["tilt_deg"], values["azimuth_deg"]),
            )
    for value in (0, 90):
        _plant(db_connection, f"tilt{value}")
        db_connection.execute("UPDATE plants SET tilt_deg = %s WHERE plant_id = %s", (value, f"tilt{value}"))
    for value in (0, 359.9):
        _plant(db_connection, f"az{str(value).replace('.', '')}")
        db_connection.execute("UPDATE plants SET azimuth_deg = %s WHERE plant_id = %s", (value, f"az{str(value).replace('.', '')}"))
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO weather_forecast (plant_id,issued_at,ts_utc,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_speed_ms,cloud_cover_pct) VALUES ('dka_01','2024-01-01T00:00:00Z','2024-01-01T00:00:00Z',0,0,0,20,0,-0.1)")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO weather_forecast (plant_id,issued_at,ts_utc,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_speed_ms,cloud_cover_pct) VALUES ('dka_01','2024-01-01T00:00:00Z','2024-01-01T00:00:00Z',0,0,0,20,0,100.1)")
    db_connection.execute("INSERT INTO weather_forecast (plant_id,issued_at,ts_utc,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_speed_ms,cloud_cover_pct) VALUES ('dka_01','2024-01-01T00:00:00Z','2024-01-02T00:00:00Z',0,0,0,20,0,0), ('dka_01','2024-01-01T00:00:00Z','2024-01-03T00:00:00Z',0,0,0,20,0,100)")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO predictions (plant_id,ts_utc,issued_at,clear_sky_kw,raw_pred_kw,validated_pred_kw,model_version,core_version) VALUES ('dka_01','2024-01-01T00:00:00Z','2024-01-01T00:00:00Z',-0.1,-1,0,'m1','c1')")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO predictions (plant_id,ts_utc,issued_at,clear_sky_kw,raw_pred_kw,validated_pred_kw,model_version,core_version) VALUES ('dka_01','2024-01-02T00:00:00Z','2024-01-01T00:00:00Z',0,-1,-0.1,'m1','c1')")
    db_connection.execute("INSERT INTO predictions (plant_id,ts_utc,issued_at,clear_sky_kw,raw_pred_kw,validated_pred_kw,model_version,core_version) VALUES ('dka_01','2024-01-03T00:00:00Z','2024-01-01T00:00:00Z',0,-1,0,'m1','c1')")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01','2024-01-01',0,-0.1,'OK')")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01','2024-01-01',0,100.1,'OK')")
    with pytest.raises(psycopg.errors.CheckViolation):
        db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01','2024-01-01',0,0,'INVALID')")
    for index, status in enumerate(("OK", "WATCH", "CLEAN")):
        db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01',%s,0,0,%s)", (datetime(2024, 6, 1 + index).date(), status))
    with pytest.raises(CheckViolation):
        db_connection.execute("INSERT INTO alerts (plant_id,ts_utc,rule_type,severity,message) VALUES ('dka_01','2024-01-01T00:00:00Z','FAULT','INVALID','x')")
    for index, rule_type in enumerate(("SOILING", "FAULT", "CLIPPING", "HIGH_RAMP", "MODEL_DRIFT")):
        db_connection.execute("INSERT INTO alerts (plant_id,ts_utc,rule_type,severity,message) VALUES ('dka_01',%s,%s,'INFO','x')", (datetime(2024, 7, 1 + index, tzinfo=timezone.utc), rule_type))
    for index, severity in enumerate(("INFO", "WARNING", "CRITICAL")):
        db_connection.execute("INSERT INTO alerts (plant_id,ts_utc,rule_type,severity,message) VALUES ('dka_01',%s,'FAULT',%s,'x')", (datetime(2024, 8, 1 + index, tzinfo=timezone.utc), severity))


def test_seed_matches_config_and_alert_defaults(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    config = load_plant_config(repo_root / "plant_config.yaml")
    row = db_connection.execute("SELECT plant_id, lat, lon, elevation_m, tz, capacity_kwp, inverter_ac_cap_kw, tilt_deg, azimuth_deg, gamma, calibration_factor, ref_temp_c, night_threshold_kw, name FROM plants WHERE plant_id = 'dka_01'").fetchone()
    plant_data = yaml.safe_load((repo_root / "plant_config.yaml").read_text(encoding="utf-8"))["plant"]
    expected = (config.plant_id, config.lat, config.lon, config.elevation_m, config.tz, config.capacity_kwp, config.inverter_ac_cap_kw, config.tilt_deg, config.azimuth_deg, config.gamma_per_c, config.calibration_factor, config.ref_temp_c, config.night_threshold_kw, plant_data["name"])
    for actual, value in zip(row, expected, strict=True):
        assert actual == pytest.approx(value) if isinstance(value, float) else actual == value
    first = db_connection.execute("INSERT INTO alerts (plant_id, ts_utc, rule_type, severity, message) VALUES ('dka_01','2024-01-01T00:00:00Z','FAULT','INFO','x') RETURNING id,acknowledged").fetchone()
    second = db_connection.execute("INSERT INTO alerts (plant_id, ts_utc, rule_type, severity, message) VALUES ('dka_01','2024-01-02T00:00:00Z','FAULT','INFO','x') RETURNING id,acknowledged").fetchone()
    assert second[0] == first[0] + 1 and first[1] is False and second[1] is False
    indexes = {row[0] for row in db_connection.execute("SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()")}
    assert "idx_alerts_unacknowledged" in indexes


def test_utc_round_trip_and_reference_clock(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    local = datetime(2024, 6, 1, 9, 30, tzinfo=ZoneInfo("Australia/Darwin"))
    _insert_measurement(db_connection, ts=local)
    stored = db_connection.execute("SELECT ts_utc FROM measurements").fetchone()[0]
    assert stored == datetime(2024, 6, 1, tzinfo=timezone.utc)
    assert stored.utcoffset() is not None
    start = datetime(2024, 6, 1, 1, tzinfo=timezone.utc)
    for hour in range(48):
        _insert_measurement(db_connection, ts=start + timedelta(hours=hour))
    latest = db_connection.execute("SELECT MAX(ts_utc) FROM measurements WHERE plant_id = 'dka_01'").fetchone()[0]
    assert latest == start + timedelta(hours=47)
    count = db_connection.execute("SELECT count(*) FROM measurements WHERE plant_id = 'dka_01' AND ts_utc > (SELECT MAX(ts_utc) FROM measurements WHERE plant_id = 'dka_01') - INTERVAL '24 hours'").fetchone()[0]
    assert count == 24
    clock_count = db_connection.execute("SELECT count(*) FROM measurements WHERE plant_id = 'dka_01' AND ts_utc > NOW() - INTERVAL '24 hours'").fetchone()[0]
    assert clock_count == 0


def test_time_series_upserts_are_idempotent(repo_root: Path, db_connection: Any) -> None:
    _base(repo_root, db_connection)
    ts = datetime(2024, 6, 1, tzinfo=timezone.utc)
    issued = datetime(2024, 5, 31, tzinfo=timezone.utc)
    operations = [
        ("measurements", "(plant_id,ts_utc,ghi_wm2,power_kw,quality_flag)", "VALUES ('dka_01',%s,1,1,'ok')", "ghi_wm2=EXCLUDED.ghi_wm2,power_kw=EXCLUDED.power_kw,quality_flag=EXCLUDED.quality_flag", "SELECT ghi_wm2,power_kw FROM measurements WHERE plant_id='dka_01' AND ts_utc=%s", (ts,), ("plant_id,ts_utc",), (2, 2)),
        ("weather_forecast", "(plant_id,issued_at,ts_utc,ghi_wm2,dni_wm2,dhi_wm2,temp_air_c,wind_speed_ms,cloud_cover_pct)", "VALUES ('dka_01',%s,%s,1,1,1,20,2,10)", "ghi_wm2=EXCLUDED.ghi_wm2,dni_wm2=EXCLUDED.dni_wm2,dhi_wm2=EXCLUDED.dhi_wm2,temp_air_c=EXCLUDED.temp_air_c,wind_speed_ms=EXCLUDED.wind_speed_ms,cloud_cover_pct=EXCLUDED.cloud_cover_pct", "SELECT ghi_wm2,cloud_cover_pct FROM weather_forecast WHERE plant_id='dka_01' AND issued_at=%s AND ts_utc=%s", (issued, ts), ("plant_id,issued_at,ts_utc",), (2, 90)),
        ("predictions", "(plant_id,ts_utc,issued_at,clear_sky_kw,raw_pred_kw,validated_pred_kw,model_version,core_version,guardrail_activated,rule_hit,fallback_used)", "VALUES ('dka_01',%s,%s,1,1,1,'m1','c1',FALSE,NULL,FALSE)", "clear_sky_kw=EXCLUDED.clear_sky_kw,raw_pred_kw=EXCLUDED.raw_pred_kw,validated_pred_kw=EXCLUDED.validated_pred_kw,core_version=EXCLUDED.core_version,guardrail_activated=EXCLUDED.guardrail_activated,rule_hit=EXCLUDED.rule_hit,fallback_used=EXCLUDED.fallback_used", "SELECT clear_sky_kw,raw_pred_kw,validated_pred_kw FROM predictions WHERE plant_id='dka_01' AND ts_utc=%s AND issued_at=%s AND model_version='m1'", (ts, issued, "m1"), ("plant_id,ts_utc,issued_at,model_version",), (2, 2, 2)),
    ]
    for table, columns, values, updates, select, key_values, key_columns, expected in operations:
        insert = f"INSERT INTO {table} {columns} {values}"
        conflict = f" ON CONFLICT ({key_columns[0]}) DO UPDATE SET {updates}"
        insert_values = key_values[:2] if table == "predictions" else key_values
        db_connection.execute(insert + conflict, insert_values)
        second_values = values.replace("1,1,'ok'", "2,2,'interpolated'").replace(",1,1,1,20,2,10)", ",2,2,2,20,3,90)").replace(",1,1,1,'m1','c1',FALSE,NULL,FALSE)", ",2,2,2,'m1','c2',TRUE,'limit',TRUE)")
        db_connection.execute(f"INSERT INTO {table} {columns} {second_values}" + conflict, insert_values)
        filters = " AND ".join(f"{column.strip()}=%s" for column in key_columns[0].split(",")[1:])
        count = db_connection.execute(f"SELECT count(*) FROM {table} WHERE plant_id='dka_01' AND {filters}", key_values).fetchone()[0]
        assert count == 1
        with pytest.raises(psycopg.errors.UniqueViolation):
            db_connection.execute(insert, insert_values)
        assert db_connection.execute(select, insert_values).fetchone() == expected
    db_connection.execute("INSERT INTO predictions (plant_id,ts_utc,issued_at,clear_sky_kw,raw_pred_kw,validated_pred_kw,model_version,core_version) VALUES ('dka_01',%s,%s,1,1,1,'m2','c1')", (ts, issued))
    assert db_connection.execute("SELECT count(*) FROM predictions WHERE plant_id='dka_01' AND ts_utc=%s AND issued_at=%s", (ts, issued)).fetchone()[0] == 2
    db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01','2024-06-01',1,1,'OK') ON CONFLICT (plant_id,date_utc) DO UPDATE SET pr_tc=EXCLUDED.pr_tc,soiling_loss_pct=EXCLUDED.soiling_loss_pct,status=EXCLUDED.status")
    db_connection.execute("INSERT INTO plant_health_daily (plant_id,date_utc,pr_tc,soiling_loss_pct,status) VALUES ('dka_01','2024-06-01',2,2,'CLEAN') ON CONFLICT (plant_id,date_utc) DO UPDATE SET pr_tc=EXCLUDED.pr_tc,soiling_loss_pct=EXCLUDED.soiling_loss_pct,status=EXCLUDED.status")
    assert db_connection.execute("SELECT pr_tc,status FROM plant_health_daily WHERE plant_id='dka_01' AND date_utc='2024-06-01'").fetchone() == (2, "CLEAN")
