from types import SimpleNamespace
from datetime import date

from worker import jobs
import pandas as pd


def test_replay_job_writes_rows_to_database(monkeypatch, capsys):
    fake_records = [
        SimpleNamespace(
            ts_utc=f"2023-01-01T{hour:02d}:00:00Z",
            poa_wm2=500.0,
            temp_module_c=None,
            power_kw=100.0,
            quality_flag="ok",
        )
        for hour in range(24)
    ]
    fake_result = SimpleNamespace(records_received=24)
    captured = {}

    class FakeCursor:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def executemany(self, sql, rows):
            captured["sql"] = sql
            captured["rows"] = rows

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    monkeypatch.setattr(jobs, "get_measurements", lambda plant_id, target_date: fake_records)
    monkeypatch.setattr(jobs, "validate_measurement_batch", lambda records: fake_result)
    monkeypatch.setattr(jobs, "get_connection", lambda: FakeConnection())

    jobs.replay_job(date(2023, 1, 1))

    output = capsys.readouterr().out

    assert "ON CONFLICT (plant_id, ts_utc) DO UPDATE" in captured["sql"]
    assert len(captured["rows"]) == 24
    assert captured["rows"][0][0] == "dka_01"
    assert "24 records" in output
    assert "dka_01" in output
    assert "2023-01-01" in output

def _fake_soiling_connection(select_rows, captured):
    """Fake DB connection: serves telemetry rows and records every write."""
    columns = ["ts_utc", "power_kw", "poa_wm2", "temp_air_c",
               "wind_speed_ms", "quality_flag"]

    class FakeCursor:
        description = [SimpleNamespace(name=c) for c in columns]
        rowcount = 1

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            captured.setdefault("executes", []).append((sql, params))

        def executemany(self, sql, rows):
            captured["upsert_sql"] = sql
            captured["upsert_rows"] = rows

        def fetchall(self):
            return select_rows

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    return FakeConnection


def _patch_soiling_deps(monkeypatch, select_rows, result_df, captured):
    monkeypatch.setattr(
        jobs, "get_connection",
        lambda: _fake_soiling_connection(select_rows, captured)(),
    )
    monkeypatch.setattr(jobs, "load_plant_config", lambda path: object())
    monkeypatch.setattr(
        jobs, "analyze_plant_soiling", lambda df, config: result_df
    )


def _soiling_result(status="OK", event=None, ready=True):
    return pd.DataFrame([{
        "date_utc": date(2023, 1, 2),
        "valid_hours": 7,
        "pr_tc": 0.98,
        "pr_smooth": 0.98,
        "ref_pr": 1.0,
        "soiling_loss_pct": 3.0 if status != "OK" else 0.5,
        "status": status,
        "is_recovery_event": False,
        "event": event,
        "is_baseline_ready": ready,
    }])


FAKE_ROW = (
    pd.Timestamp("2023-01-02T01:00:00Z"), 1.0, 500.0, 30.0, 2.0, "ok"
)


def test_soiling_job_skips_writes_on_cold_start(monkeypatch, capsys):
    captured = {}
    _patch_soiling_deps(
        monkeypatch, [FAKE_ROW], _soiling_result(ready=False), captured
    )

    jobs.soiling_job(date(2023, 1, 2))

    output = capsys.readouterr().out
    assert "Cold start" in output
    assert "upsert_rows" not in captured


def test_soiling_job_writes_health_rows_without_alert_when_ok(
    monkeypatch, capsys
):
    captured = {}
    _patch_soiling_deps(
        monkeypatch, [FAKE_ROW], _soiling_result(status="OK"), captured
    )

    jobs.soiling_job(date(2023, 1, 2))

    output = capsys.readouterr().out
    assert "ON CONFLICT (plant_id, date_utc) DO UPDATE" in captured["upsert_sql"]
    assert len(captured["upsert_rows"]) == 1
    assert "No alert raised." in output


def test_soiling_job_raises_watch_alert(monkeypatch, capsys):
    captured = {}
    _patch_soiling_deps(
        monkeypatch, [FAKE_ROW], _soiling_result(status="WATCH"), captured
    )

    jobs.soiling_job(date(2023, 1, 2))

    output = capsys.readouterr().out
    alert_params = captured["executes"][-1][1]
    assert "WHERE NOT EXISTS" in captured["executes"][-1][0]
    assert alert_params[2] == "soiling_watch"
    assert alert_params[3] == "WARNING"
    assert "soiling_watch/WARNING" in output

def _fake_forecast_connection(weather_rows, soiling_row, captured):
    """Fake DB connection for forecast_job: serves weather/soiling, records upserts."""
    weather_columns = ["ts_utc", "ghi_wm2", "dni_wm2", "dhi_wm2",
                       "temp_air_c", "wind_speed_ms", "cloud_cover_pct"]
    issued_at = pd.Timestamp("2023-06-01T00:00:00Z").to_pydatetime()

    class FakeCursor:
        description = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, sql, params=None):
            self._last = sql
            if "FROM weather_forecast" in sql and "ts_utc, ghi_wm2" in sql:
                self.description = [SimpleNamespace(name=c) for c in weather_columns]

        def fetchall(self):
            return weather_rows

        def fetchone(self):
            if "plant_health_daily" in self._last:
                return soiling_row
            return (issued_at,)

        def executemany(self, sql, rows):
            captured["sql"] = sql
            captured["rows"] = rows

    class FakeConnection:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return FakeCursor()

    return FakeConnection


def _weather_rows():
    base = pd.Timestamp("2023-06-02T00:00:00Z")
    return [
        (base + pd.Timedelta(hours=h), 900.0, 800.0, 100.0, 30.0, 2.0, 20.0)
        for h in range(3)
    ]


def _fake_features():
    index = pd.DatetimeIndex(
        pd.date_range("2023-06-02", periods=3, freq="h", tz="UTC")
    )
    return pd.DataFrame(
        {
            "clear_sky_pu": [0.0, 0.5, 0.5],
            "cloud_cover": [20.0, 20.0, 20.0],
            **{c: 0.0 for c in jobs.FEATURE_COLUMNS
               if c not in ("clear_sky_pu", "cloud_cover")},
        },
        index=index,
    )


class _FakeBooster:
    def predict(self, dmatrix):
        return [0.8, 0.8, 0.8]


def _patch_forecast_deps(monkeypatch, weather_rows, soiling_row, captured,
                         model=True):
    monkeypatch.setattr(
        jobs, "get_connection",
        lambda: _fake_forecast_connection(weather_rows, soiling_row, captured)(),
    )
    monkeypatch.setattr(
        jobs, "load_active_model",
        lambda: (_FakeBooster(), {"model_version": "test_v1"}) if model else None,
    )
    monkeypatch.setattr(jobs, "load_plant_config", lambda path: SimpleNamespace(
        capacity_kwp=5.4, inverter_ac_cap_kw=5.0))
    monkeypatch.setattr(jobs, "build_features", lambda df, config: _fake_features())
    monkeypatch.setattr(jobs.xgb, "DMatrix", lambda data, feature_names=None: data)


def test_forecast_job_skips_without_active_model(monkeypatch, capsys):
    captured = {}
    _patch_forecast_deps(monkeypatch, _weather_rows(), (10.0,), captured, model=False)

    jobs.forecast_job(date(2023, 6, 1))

    assert "no ACTIVE model" in capsys.readouterr().out
    assert "rows" not in captured


def test_forecast_job_skips_without_weather(monkeypatch, capsys):
    captured = {}
    _patch_forecast_deps(monkeypatch, [], (10.0,), captured)

    jobs.forecast_job(date(2023, 6, 1))

    assert "no weather forecast" in capsys.readouterr().out
    assert "rows" not in captured


def test_forecast_job_applies_soiling_before_guardrails(monkeypatch):
    captured = {}
    _patch_forecast_deps(monkeypatch, _weather_rows(), (10.0,), captured)

    jobs.forecast_job(date(2023, 6, 1))

    assert "ON CONFLICT (plant_id, ts_utc, issued_at, model_version)" in captured["sql"]
    assert len(captured["rows"]) == 3
    night, day = captured["rows"][0], captured["rows"][1]
    # night hour: clear_sky 0 -> everything 0
    assert night[3] == 0.0 and night[5] == 0.0
    # day hour: clear_sky = 0.5*5.4 = 2.7; raw = 0.8*2.7 = 2.16; derated = 2.16*0.9
    assert abs(day[3] - 2.7) < 1e-9
    assert abs(day[4] - 2.16) < 1e-9
    assert abs(day[5] - 1.944) < 1e-9
    assert day[6] is None          # soiling available -> no flag
    assert day[7] == "test_v1"


def test_forecast_job_flags_cold_start(monkeypatch):
    captured = {}
    _patch_forecast_deps(monkeypatch, _weather_rows(), None, captured)

    jobs.forecast_job(date(2023, 6, 1))

    day = captured["rows"][1]
    assert day[6] == "soiling_unavailable"
    assert abs(day[5] - 2.16) < 1e-9   # no derating in cold start