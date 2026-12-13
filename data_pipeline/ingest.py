"""DKASC telemetry and Open-Meteo weather data ingestion."""

import re
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd

from . import config as C


DEFAULT_WEATHER_CSV_PATH = Path("data/raw/open_meteo_dka_2023_2025.csv")

WEATHER_COLUMNS = (
    "ts_utc",
    "ghi_wm2",
    "dni_wm2",
    "dhi_wm2",
    "temp_ambient_c",
    "wind_speed_ms",
    "cloud_cover_pct",
)

_NUMERIC_BOUNDS: dict[str, tuple[float | None, float | None]] = {
    "ghi_wm2": (0.0, None),
    "dni_wm2": (0.0, None),
    "dhi_wm2": (0.0, None),
    "temp_ambient_c": (None, None),
    "wind_speed_ms": (0.0, None),
    "cloud_cover_pct": (0.0, 100.0),
}


def _parse_single_aware_timestamp(raw_ts: object) -> pd.Timestamp:
    """Parse one timestamp value and require an explicit timezone offset before UTC conversion."""
    try:
        parsed_ts = pd.Timestamp(raw_ts)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"Invalid ts_utc timestamp {raw_ts!r}: {exc}") from exc
    if pd.isna(parsed_ts) or parsed_ts.tzinfo is None:
        raise ValueError(f"ts_utc timestamps must be timezone-aware, got {raw_ts!r}")
    return parsed_ts.tz_convert("UTC")


def _parse_utc_timestamps(ts_series: pd.Series) -> pd.Series:
    """Validate explicit timezone awareness on ts_utc values and convert them to UTC."""
    if pd.api.types.is_bool_dtype(ts_series) or pd.api.types.is_numeric_dtype(ts_series):
        raise ValueError("ts_utc must contain ISO timestamp strings with explicit timezone offsets")

    try:
        parsed = pd.to_datetime(ts_series, utc=False)
    except (ValueError, TypeError):
        utc_list = [_parse_single_aware_timestamp(raw) for raw in ts_series.tolist()]
        return pd.Series(pd.DatetimeIndex(utc_list), index=ts_series.index)

    if not isinstance(parsed.dtype, pd.DatetimeTZDtype):
        raise ValueError("ts_utc timestamps must be timezone-aware (explicit offset or 'Z')")
    if parsed.isna().any():
        raise ValueError("ts_utc contains NaT values")
    return parsed.dt.tz_convert("UTC")


def _validate_numeric_columns(weather_df: pd.DataFrame) -> None:
    """Validate non-bool numeric types, finiteness, and physical bounds for weather columns."""
    for column, (min_val, max_val) in _NUMERIC_BOUNDS.items():
        series = weather_df[column]
        if pd.api.types.is_bool_dtype(series):
            raise ValueError(f"Weather column '{column}' must be numeric, not boolean")
        if not pd.api.types.is_numeric_dtype(series):
            raise ValueError(f"Weather column '{column}' must be numeric, got {series.dtype}")

        values = series.to_numpy(dtype="float64")
        if not np.isfinite(values).all():
            raise ValueError(f"Weather column '{column}' contains non-finite (Inf/-Inf) values")
        if min_val is not None and (values < min_val).any():
            raise ValueError(f"Weather column '{column}' must be >= {min_val}")
        if max_val is not None and (values > max_val).any():
            raise ValueError(f"Weather column '{column}' must be <= {max_val}")


def ingest_open_meteo(csv_path: Path = DEFAULT_WEATHER_CSV_PATH) -> pd.DataFrame:
    """Load and validate hourly Open-Meteo weather data in UTC."""
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing weather CSV: {csv_path}")

    try:
        weather_df = pd.read_csv(csv_path)
    except pd.errors.EmptyDataError as exc:
        raise ValueError(f"Weather CSV is empty: {csv_path}") from exc

    if tuple(weather_df.columns) != WEATHER_COLUMNS:
        raise ValueError(
            f"Weather CSV columns must be exactly {list(WEATHER_COLUMNS)}, "
            f"got {list(weather_df.columns)}"
        )

    if weather_df.empty:
        raise ValueError(f"Weather CSV contains 0 data rows: {csv_path}")

    if weather_df.isna().any().any():
        null_columns = weather_df.columns[weather_df.isna().any()].tolist()
        raise ValueError(f"Weather CSV contains NaN values in columns: {null_columns}")

    _validate_numeric_columns(weather_df)
    weather_df["ts_utc"] = _parse_utc_timestamps(weather_df["ts_utc"])

    if weather_df["ts_utc"].duplicated().any():
        raise ValueError("Weather CSV contains duplicate ts_utc timestamps")

    weather_df = weather_df.sort_values("ts_utc", kind="stable").reset_index(drop=True)
    return weather_df


# ---------------------------------------------------------------------------------
# Room 1 - DKASC raw telemetry + merge (Sprint 1).  ingest_open_meteo() above is
# unchanged (REQ-01).
# ---------------------------------------------------------------------------------
_TS = r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}"
_QUOTED_SPLIT = re.compile(rf'(?="{_TS}")')
_PLAIN_SPLIT = re.compile(rf"(?<!^)(?={_TS})")   # any timestamp that is not at line start


def read_site_raw(csv_path: Path) -> pd.DataFrame:
    """Read the raw DKASC 5-minute CSV and repair lines where records are glued.

    The real file has one corrupted line (1,767,915) holding two records (23 fields
    instead of 14): it is split on the timestamp, the truncated first record keeps
    its first fields and the rest are NaN.  Returns a frame indexed by naive LOCAL
    (UTC+09:30) timestamp; ``attrs['n_repaired_lines']`` counts repaired lines.
    """
    csv_path = Path(csv_path)
    if not csv_path.exists():
        raise FileNotFoundError(f"Missing raw DKASC CSV: {csv_path}")
    with open(csv_path, "r", encoding="utf-8", errors="replace", newline="") as handle:
        header = [h.strip().strip('"') for h in handle.readline().rstrip("\r\n").split(",")]
        n_cols = len(header)
        first = handle.readline().rstrip("\r\n")
        splitter = _QUOTED_SPLIT if first.startswith('"') else _PLAIN_SPLIT
        lines: list[str] = []
        n_repaired = 0

        def add(line: str) -> None:
            nonlocal n_repaired
            if not line:
                return
            if line.count(",") == n_cols - 1:
                lines.append(line)
                return
            n_repaired += 1
            for record in splitter.split(line):
                if record:
                    lines.append(",".join(record.split(",")[:n_cols]))

        add(first)
        for line in handle:
            add(line.rstrip("\r\n"))

    names = ["timestamp"] + header[1:]
    raw = pd.read_csv(StringIO("\n".join(lines)), header=None, names=names, dtype=str)
    raw["timestamp"] = pd.to_datetime(raw["timestamp"], errors="coerce")
    raw = raw.dropna(subset=["timestamp"])
    for col in names[1:]:
        raw[col] = pd.to_numeric(raw[col], errors="coerce")
    raw = raw.drop_duplicates("timestamp", keep="last").sort_values("timestamp").set_index("timestamp")
    raw.attrs["n_repaired_lines"] = n_repaired
    return raw


def ingest_raw_dka(csv_path: Path) -> pd.DataFrame:
    """Ingest the raw DKASC 5-minute CSV (alias of :func:`read_site_raw`)."""
    return read_site_raw(csv_path)


def _min_points_per_hour(hour_ends: pd.DatetimeIndex) -> pd.Series:
    """Minimum 5-min readings per hour: MIN_POINTS by day, MIN_POINTS_NIGHT at night.

    Night = solar elevation < 5 deg (solar_core).  The strict 8-of-12 rule dropped
    ~8 % of valid night hours on the real data (6-7 readings of ~0 kW).
    """
    need = pd.Series(C.MIN_POINTS, index=hour_ends)
    try:
        from solar_core.physics import calculate_solar_position

        times = hour_ends.tz_localize("UTC") if hour_ends.tz is None else hour_ends
        elev = calculate_solar_position(times, C.plant())["apparent_elevation"].to_numpy()
        need[elev < C.NIGHT_ELEVATION_DEG] = C.MIN_POINTS_NIGHT
    except ImportError:  # pragma: no cover - without solar_core keep the strict rule
        pass
    return need


def aggregate_site_hourly(site: pd.DataFrame) -> pd.DataFrame:
    """5-minute LOCAL data -> hourly UTC-indexed data (hour ending, tz-aware UTC).

    Order is fixed by Engineering Decision #4: subtract 9.5 h FIRST, THEN resample
    with ``closed='right', label='right'`` so every label is a whole UTC hour.
    An hour needs >= 8 of 12 readings.  Energy per hour is the meter difference,
    rain per hour is the sum of 5-minute counter increments.
    """
    d = site.drop(columns=[c for c in C.SITE_DROP_COLS if c in site.columns]).copy()
    d.index = d.index - pd.Timedelta(hours=C.SITE_UTC_OFFSET_HOURS)  # local -> UTC first
    d.index.name = C.INDEX_NAME

    if "Weather_Relative_Humidity" in d:
        d["Weather_Relative_Humidity"] = d["Weather_Relative_Humidity"].clip(upper=C.HUMIDITY_MAX)

    if C.SITE_RAIN_COL in d:
        rain = d[C.SITE_RAIN_COL]
        step = rain.diff()
        inc = pd.Series(np.where(step < 0, rain, step), index=d.index).where(step.notna())
        gap_min = d.index.to_series().diff().dt.total_seconds() / 60
        d["_rain_inc"] = inc.where(gap_min <= C.MAX_RAIN_GAP_MIN)

    mean_cols = [c for c in C.SITE_MEAN_COLS if c in d.columns]
    res = d.resample("1h", closed="right", label="right")
    mean, count, n_rows = res[mean_cols].mean(), res[mean_cols].count(), res.size()
    need = _min_points_per_hour(mean.index)      # 8 by day, 4 at night (Spec 4.3)
    hourly = mean.where(count.ge(need, axis=0)).rename(columns=C.SITE_MEAN_COLS)
    if "_rain_inc" in d:
        rcount = res["_rain_inc"].count()
        hourly["rain_mm_site"] = res["_rain_inc"].sum(min_count=1).where(rcount >= need)
    if C.SITE_ENERGY_COL in d:
        diff = res[C.SITE_ENERGY_COL].last().diff()
        hourly["energy_kwh_site"] = diff.where(diff >= 0)  # negative step = meter reset
    hourly = hourly[n_rows >= need]
    hourly.index = hourly.index.tz_localize("UTC")
    hourly.index.name = C.INDEX_NAME
    return hourly


def normalize_open_meteo_raw(csv_path: Path) -> pd.DataFrame:
    """Raw Open-Meteo download -> the canonical WEATHER_COLUMNS frame.

    Accepts the original download (optional 3 metadata lines, column units such as
    ``wind_speed_10m (km/h)``).  Wind is converted to m/s when the header says km/h.
    The result goes through the same validation as :func:`ingest_open_meteo`.
    """
    text = Path(csv_path).read_text(encoding="utf-8", errors="replace").splitlines()
    start = next((i for i, ln in enumerate(text) if ln.lower().startswith("time")), None)
    if start is None:
        raise ValueError(f"No 'time' header found in Open-Meteo file: {csv_path}")
    frame = pd.read_csv(StringIO("\n".join(text[start:])))
    units = {re.sub(r"\s*\(.*\)$", "", c).strip(): c for c in frame.columns}
    frame.columns = [re.sub(r"\s*\(.*\)$", "", c).strip() for c in frame.columns]
    missing = [c for c in C.OPEN_METEO_RENAME if c not in frame.columns]
    if missing:
        raise ValueError(f"Open-Meteo file is missing columns: {missing}")
    frame = frame[list(C.OPEN_METEO_RENAME)].rename(columns=C.OPEN_METEO_RENAME)
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)   # naive, 'Z' and +00:00 all work
    frame = frame[list(WEATHER_COLUMNS)]
    if frame.empty:
        raise ValueError(f"Open-Meteo file has no data rows: {csv_path}")
    numeric = list(WEATHER_COLUMNS[1:])
    frame[numeric] = frame[numeric].apply(pd.to_numeric, errors="coerce")
    if frame.isna().any().any():
        raise ValueError(f"Open-Meteo file has NaN/non-numeric values in: {frame.columns[frame.isna().any()].tolist()}")
    _validate_numeric_columns(frame)          # BEFORE any unit conversion
    if frame["ts_utc"].duplicated().any():
        raise ValueError("Open-Meteo file contains duplicate timestamps")
    if "km/h" in units["wind_speed_10m"].lower():
        frame["wind_speed_ms"] = frame["wind_speed_ms"] * C.KMH_TO_MS
    return frame.sort_values("ts_utc", kind="stable").reset_index(drop=True)


def load_weather_hourly(csv_path: Path) -> pd.DataFrame:
    """Canonical Open-Meteo file -> :func:`ingest_open_meteo`; raw download -> normalized.

    Returns the six weather columns indexed by tz-aware UTC ``ts_utc``.
    """
    csv_path = Path(csv_path)
    first_line = csv_path.read_text(encoding="utf-8", errors="replace").split("\n", 1)[0]
    frame = ingest_open_meteo(csv_path) if first_line.startswith("ts_utc") else normalize_open_meteo_raw(csv_path)
    return frame.set_index("ts_utc")[list(WEATHER_COLUMNS[1:])]


def merge_hourly(site_hourly: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Left-join onto a COMPLETE hourly UTC index (first..last hour present in both).

    Hours the site did not record stay as NaN rows; nothing is filled here.
    """
    start = max(site_hourly.index.min(), weather.index.min())
    end = min(site_hourly.index.max(), weather.index.max())
    if start > end:
        raise ValueError(
            f"Site data ({site_hourly.index.min()} .. {site_hourly.index.max()}) and weather data "
            f"({weather.index.min()} .. {weather.index.max()}) do not overlap"
        )
    full = pd.date_range(start, end, freq="1h", name=C.INDEX_NAME)
    return pd.DataFrame(index=full).join(weather).join(site_hourly)


def ingest(site_csv: Path, weather_csv: Path) -> pd.DataFrame:
    """Raw files -> merged hourly UTC table (no cleaning)."""
    return merge_hourly(aggregate_site_hourly(read_site_raw(site_csv)), load_weather_hourly(weather_csv))


def read_hourly_csv(csv_path: Path) -> pd.DataFrame:
    """Read a Room 1 CSV (``ts_utc`` as ISO-8601 'Z') back into a UTC-indexed frame."""
    frame = pd.read_csv(csv_path)
    frame[C.INDEX_NAME] = pd.to_datetime(frame[C.INDEX_NAME], utc=True)
    return frame.set_index(C.INDEX_NAME)
