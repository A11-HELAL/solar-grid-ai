"""Timezone shifting (-9.5h to UTC), resampling, quality flagging, model-table export.

Input : merged hourly UTC table from ``ingest.ingest`` (complete regular index, NaN holes)
Output: * hourly_clean  - same regular index, one of the 5 locked ``quality_flag`` values
        * model_table   - only ok / interpolated rows, zero NaN, no on-site sensor columns,
                          chronological ``split`` column (70/15/15)
``fillna(0)`` is never used on telemetry.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from . import config as C
from . import ingest as ig


# ---------------------------------------------------------------------------------
# gaps
# ---------------------------------------------------------------------------------
def run_lengths(mask: pd.Series) -> pd.Series:
    """Length of the run of True values each True row belongs to (0 for False rows).

    Used for NaN runs (gap length) and for any other contiguous-run measurement.
    (``Series.interpolate(limit=N)`` would fill the FIRST N hours of a longer gap, so
    run lengths are measured explicitly.)
    """
    group = (~mask).cumsum()
    return mask.groupby(group).transform("sum").where(mask, 0)


def fill_short_gaps(series: pd.Series, max_gap: int = C.MAX_INTERP_GAP_H,
                    invalid: pd.Series | None = None):
    """Linearly interpolate INTERIOR gaps of <= max_gap hours only.

    ``invalid`` marks hours holding a value that must never be trusted (out_of_range /
    fault_suspect): they are treated as NaN for the interpolation input, so they can
    never act as an anchor, and they are never overwritten.  Only genuine gaps
    (NaN in ``series``) are filled.  Returns ``(filled, mask_of_filled_hours)``.
    """
    work = series if invalid is None else series.where(~invalid)
    isna = work.isna()
    interp = work.interpolate(method="time", limit_area="inside")
    fill = isna & (run_lengths(isna) <= max_gap) & interp.notna()
    fill &= series.isna()
    out = series.copy()
    out[fill] = interp[fill]
    return out, fill


# ---------------------------------------------------------------------------------
# night / day
# ---------------------------------------------------------------------------------
def night_mask(index: pd.DatetimeIndex, ghi: pd.Series | None = None) -> pd.Series:
    """True where the sun is below 5 deg (solar_core); falls back to GHI <= 0 without it."""
    try:
        from solar_core.physics import calculate_solar_position

        elevation = calculate_solar_position(index, C.plant())["apparent_elevation"]
        return pd.Series(elevation.to_numpy() < C.NIGHT_ELEVATION_DEG, index=index)
    except ImportError:  # pragma: no cover
        if ghi is None:
            raise
        return ghi.le(0.0)


# ---------------------------------------------------------------------------------
# flags
# ---------------------------------------------------------------------------------
def _weather_invalid(out: pd.DataFrame, col: str) -> pd.Series:
    """Value present but impossible: non-finite or outside the physical bounds."""
    lo, hi = ig._NUMERIC_BOUNDS[col]
    bad = pd.Series(np.isinf(out[col].to_numpy(dtype="float64")), index=out.index)
    if lo is not None:
        bad |= out[col].lt(lo)
    if hi is not None:
        bad |= out[col].gt(hi)
    if col == "temp_ambient_c":
        bad |= out[col].lt(C.RANGE_TEMP_C[0]) | out[col].gt(C.RANGE_TEMP_C[1])
    return bad


def _flatline_fault(power: pd.Series, irr: pd.Series, day_on: pd.Series) -> pd.Series:
    """Flag whole runs of identical non-zero daytime power while the sun changes.

    A run = consecutive daytime hours with exactly the same power.  It is flagged when
    it lasts >= FLATLINE_MIN_HOURS and irradiance varies by >= FLATLINE_IRR_SPREAD
    W/m2 *inside that run only* (strict per-run computation).
    """
    same = power.diff().abs().le(1e-9) & day_on & day_on.shift(1, fill_value=False)
    run_id = (~same).cumsum()                       # a new run starts wherever not `same`
    rows = day_on & power.notna()
    grp = run_id.where(rows)
    run_len = grp.groupby(grp).transform("size")
    spread = irr.groupby(grp).transform("max") - irr.groupby(grp).transform("min")
    return rows & run_len.ge(C.FLATLINE_MIN_HOURS) & spread.ge(C.FLATLINE_IRR_SPREAD)


def tag_quality(merged: pd.DataFrame) -> pd.DataFrame:
    """Return the cleaned hourly table with a ``quality_flag`` for every hour.

    Steps: clamp night noise -> evaluate range / fault rules on RAW values ->
    interpolate <= 2 h gaps (never using, or overwriting, invalid hours) -> tag.
    Priority: ``missing > out_of_range > fault_suspect > interpolated > ok``.
    ``power_kw`` is NaN on every ``missing`` hour.
    """
    plant = C.plant()
    out = merged.copy()
    value_cols = [C.TARGET, *C.WEATHER_FEATURES] + ([C.POA_COL] if C.POA_COL in out else [])
    is_inf = pd.DataFrame(np.isinf(out[value_cols].to_numpy(dtype="float64")),
                          index=out.index, columns=value_cols)
    out[value_cols] = out[value_cols].replace([np.inf, -np.inf], np.nan)
    night = night_mask(out.index, out["ghi_wm2"])

    # 1. night noise: small negative inverter standby draw -> 0.0 kW (stays 'ok');
    #    poa 0..5 W/m2 night noise -> 0.0
    p = out[C.TARGET]
    out.loc[night & p.lt(0) & p.ge(-plant.night_threshold_kw), C.TARGET] = 0.0
    if C.POA_COL in out:
        poa = out[C.POA_COL]
        out.loc[night & poa.ge(0) & poa.lt(C.NIGHT_POA_NOISE_WM2), C.POA_COL] = 0.0

    raw_power = out[C.TARGET].copy()
    irr = out[C.POA_COL].fillna(out["ghi_wm2"]) if C.POA_COL in out else out["ghi_wm2"]

    # 2. out_of_range (raw values)
    cap = C.RANGE_POWER_FACTOR * plant.capacity_kwp
    power_bad = raw_power.lt(0) | raw_power.gt(cap) | is_inf[C.TARGET]  # negatives left are real
    invalid = {C.TARGET: power_bad.copy()}
    for col in C.WEATHER_FEATURES:
        invalid[col] = _weather_invalid(out.assign(**{col: out[col]}), col) | is_inf[col]
    bad = power_bad.copy()
    for col in C.WEATHER_FEATURES:
        bad |= invalid[col]
    if C.POA_COL in out:
        bad |= (out[C.POA_COL].lt(C.RANGE_POA[0]) | out[C.POA_COL].gt(C.RANGE_POA[1])
                | is_inf[C.POA_COL])

    # 3. fault_suspect (raw values, daytime only)
    sunny_dead = (~night) & raw_power.lt(C.FAULT_POWER_KW) & irr.ge(C.FAULT_IRR_WM2)
    fault = run_lengths(sunny_dead) >= C.FAULT_MIN_HOURS
    day_on = (~night) & raw_power.gt(plant.night_threshold_kw)
    fault |= _flatline_fault(raw_power, irr, day_on)
    invalid[C.TARGET] = invalid[C.TARGET] | fault

    # 4. gaps: <= 2 h interpolate, > 2 h stay NaN; invalid hours are never anchors
    filled_any = pd.Series(False, index=out.index)
    absent = pd.Series(False, index=out.index)
    for col in [C.TARGET, *C.WEATHER_FEATURES]:
        out[col], mask = fill_short_gaps(out[col], invalid=invalid[col])
        filled_any |= mask
        absent |= out[col].isna() & ~invalid[col]       # truly no data (not merely invalid)

    flag = pd.Series(C.FLAG_OK, index=out.index, dtype=object)
    flag[filled_any] = C.FLAG_INTERP
    flag[fault] = C.FLAG_FAULT
    flag[bad] = C.FLAG_RANGE
    flag[absent] = C.FLAG_MISSING
    out.loc[absent, C.TARGET] = np.nan                  # missing => power_kw is NaN
    out[C.FLAG_COL] = pd.Categorical(flag, categories=list(C.QUALITY_FLAGS))
    return out


def add_module_temperature(df: pd.DataFrame) -> pd.DataFrame:
    """Add ``temp_module_c`` (Faiman, solar_core) where POA, air temp and wind are usable."""
    out = df.copy()
    out[C.TEMP_MODULE_COL] = np.nan
    if C.POA_COL not in out:
        return out
    from solar_core.physics import calculate_faiman_cell_temperature

    inputs = out[[C.POA_COL, "temp_ambient_c", "wind_speed_ms"]].to_numpy(dtype="float64")
    ok = pd.Series(np.isfinite(inputs).all(axis=1), index=out.index) & out[C.POA_COL].ge(0)
    if C.FLAG_COL in out:
        ok &= out[C.FLAG_COL].astype(str) != C.FLAG_RANGE
    if ok.any():
        sub = out.loc[ok]
        out.loc[ok, C.TEMP_MODULE_COL] = calculate_faiman_cell_temperature(
            sub[C.POA_COL], sub["temp_ambient_c"], sub["wind_speed_ms"]
        ).to_numpy()
    return out


def clean_and_resample_hourly(raw_df: pd.DataFrame, weather_df: pd.DataFrame) -> pd.DataFrame:
    """5-minute LOCAL site data + hourly UTC weather -> ``hourly_clean`` table.

    Shifts -9.5 h to UTC, resamples (closed/label right), merges, tags, validates.
    """
    merged = ig.merge_hourly(ig.aggregate_site_hourly(raw_df), weather_df)
    return clean(merged)


def clean(merged: pd.DataFrame) -> pd.DataFrame:
    """Merged hourly table -> hourly_clean (canonical columns + quality_flag)."""
    out = add_module_temperature(tag_quality(merged))
    out = out[[*C.HOURLY_CLEAN_COLUMNS, C.FLAG_COL]] if C.POA_COL in out else out
    out.index.name = C.INDEX_NAME
    validate_hourly(out)
    return out


# ---------------------------------------------------------------------------------
# checks
# ---------------------------------------------------------------------------------
def validate_hourly(df: pd.DataFrame) -> None:
    """ValueError unless the index is UTC, unique, ascending, 1 h regular, :00:00."""
    idx = df.index
    if not (isinstance(idx, pd.DatetimeIndex) and str(idx.tz) == "UTC"):
        raise ValueError("index must be tz-aware UTC")
    if not idx.is_unique:
        raise ValueError("duplicate timestamps")
    if not idx.is_monotonic_increasing:
        raise ValueError("index not ascending")
    if not ((idx.minute == 0) & (idx.second == 0)).all():
        raise ValueError("timestamps must be whole hours (:00:00Z)")
    steps = idx.to_series().diff().dropna().unique()
    if len(steps) > 1 or (len(steps) == 1 and steps[0] != pd.Timedelta("1h")):
        raise ValueError("index not regular hourly")
    if C.FLAG_COL in df:
        if df[C.FLAG_COL].isna().any():
            raise ValueError("every hour needs a quality_flag")
        if not set(df[C.FLAG_COL].astype(str)) <= set(C.QUALITY_FLAGS):
            raise ValueError("unknown quality_flag")
        miss = df[C.FLAG_COL].astype(str) == C.FLAG_MISSING
        if df.loc[miss, C.TARGET].notna().any():
            raise ValueError("missing rows must have NaN power_kw")


def night_coverage(merged: pd.DataFrame) -> dict:
    """How many night hours have NO site power (checks the minimum-readings rule)."""
    night = night_mask(merged.index, merged["ghi_wm2"])
    return {"night_hours": int(night.sum()),
            "night_hours_without_power": int(merged.loc[night, C.TARGET].isna().sum()),
            "day_hours_without_power": int(merged.loc[~night, C.TARGET].isna().sum())}


# ---------------------------------------------------------------------------------
# model table
# ---------------------------------------------------------------------------------
def chronological_split(index: pd.DatetimeIndex, fractions=C.SPLIT_FRACTIONS) -> pd.Series:
    """train / val / test labels in strict time order, cut on whole LOCAL days."""
    if abs(sum(fractions) - 1) > 1e-9:
        raise ValueError(f"split fractions must sum to 1, got {fractions}")
    days = pd.Series(index.tz_convert(C.LOCAL_TZ).normalize().tz_localize(None), index=index)
    uniq = np.sort(days.unique())
    n = len(uniq)
    i1, i2 = int(round(n * fractions[0])), int(round(n * (fractions[0] + fractions[1])))
    rank = np.searchsorted(uniq, days.values)
    return pd.Series(np.where(rank < i1, "train", np.where(rank < i2, "val", "test")),
                     index=index, name="split")


def build_model_table(hourly_clean: pd.DataFrame) -> pd.DataFrame:
    """hourly_clean -> leak-free day-ahead dataset.

    Keeps ONLY ok / interpolated rows, columns ``power_kw`` + the six weather inputs +
    ``quality_flag`` + ``split``.  On-site sensors (poa_wm2, temp_module_c, ...) are
    excluded, and the result has zero NaN.
    """
    keep = hourly_clean[C.FLAG_COL].astype(str).isin(C.TRAINABLE_FLAGS)
    table = hourly_clean.loc[keep, [C.TARGET, *C.WEATHER_FEATURES, C.FLAG_COL]].copy()
    table[C.FLAG_COL] = table[C.FLAG_COL].astype(str)
    if table.isna().any().any():
        raise ValueError("model table must not contain NaN")
    table["split"] = chronological_split(table.index)
    table.index.name = C.INDEX_NAME
    return table
