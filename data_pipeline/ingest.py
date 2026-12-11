"""DKASC telemetry and Open-Meteo weather data ingestion."""

from pathlib import Path

import numpy as np
import pandas as pd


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


def ingest_raw_dka(csv_path: Path) -> pd.DataFrame:
    """Ingest raw DKASC 5-minute CSV data stream."""
    raise NotImplementedError("data_pipeline.ingest.ingest_raw_dka is a stub")
