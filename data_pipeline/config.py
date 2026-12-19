"""Room 1 pipeline constants (gap limits, aggregation counts, quality flags, column names).

Plant ratings are NOT defined here: they come from ``solar_core.config.PlantConfig``
(single source of truth, REQ-02).
"""

from __future__ import annotations

from datetime import timedelta, timezone

try:  # Room 2 is the single source of truth for plant parameters
    from solar_core.config import PlantConfig
except ImportError:  # pragma: no cover - only when solar_core is not installed
    PlantConfig = None  # type: ignore[assignment,misc]

# ---- time ---------------------------------------------------------------------
SITE_UTC_OFFSET_HOURS = 9.5  # Australia/Darwin, fixed UTC+09:30, no DST (Decision #4)
LOCAL_TZ = timezone(timedelta(hours=SITE_UTC_OFFSET_HOURS))
INDEX_NAME = "ts_utc"

# ---- raw DKASC (5-minute) -------------------------------------------------------
SITE_MEAN_COLS = {
    "Active_Power": "power_kw",
    "Radiation_Global_Tilted": "poa_wm2",
    "Current_Phase_Average": "current_phase_avg_site",
    "Weather_Temperature_Celsius": "Weather_Temperature_Celsius_site",
    "Weather_Relative_Humidity": "humidity_site",
    "Global_Horizontal_Radiation": "Global_Horizontal_Radiation_site",
    "Diffuse_Horizontal_Radiation": "diffuse_horizontal_site",
}
SITE_ENERGY_COL = "Active_Energy_Delivered_Received"  # cumulative meter -> energy_kwh_site
SITE_RAIN_COL = "Weather_Daily_Rainfall"              # daily counter   -> rain_mm_site
# 100 %-NaN wind sensor, corrupted raw PR, wind direction, tilted diffuse: dropped
SITE_DROP_COLS = ["Wind_Speed", "Performance_Ratio", "Wind_Direction", "Radiation_Diffuse_Tilted"]

# ---- hourly aggregation ---------------------------------------------------------
MIN_POINTS = 8          # daytime: >= 8 of 12 five-minute readings per hour
MIN_POINTS_NIGHT = 4    # night (sun < 5 deg): power is ~0, a few readings are reliable
HUMIDITY_MAX = 100.0
MAX_RAIN_GAP_MIN = 15   # no rain increment across a data outage

# ---- canonical schema (REQ-03) --------------------------------------------------
TARGET = "power_kw"
POA_COL = "poa_wm2"
TEMP_MODULE_COL = "temp_module_c"
WEATHER_FEATURES = [
    "ghi_wm2", "dni_wm2", "dhi_wm2", "temp_ambient_c", "wind_speed_ms", "cloud_cover_pct",
]
HOURLY_CLEAN_COLUMNS = [TARGET, *WEATHER_FEATURES, POA_COL, TEMP_MODULE_COL]
FLAG_COL = "quality_flag"

# Raw Open-Meteo column -> canonical column
OPEN_METEO_RENAME = {
    "time": "ts_utc",
    "shortwave_radiation": "ghi_wm2",
    "direct_normal_irradiance": "dni_wm2",
    "diffuse_radiation": "dhi_wm2",
    "temperature_2m": "temp_ambient_c",
    "wind_speed_10m": "wind_speed_ms",
    "cloud_cover": "cloud_cover_pct",
}
KMH_TO_MS = 1 / 3.6

# ---- quality flags (REQ-05, locked enum) ----------------------------------------
FLAG_OK, FLAG_INTERP, FLAG_MISSING = "ok", "interpolated", "missing"
FLAG_FAULT, FLAG_RANGE = "fault_suspect", "out_of_range"
QUALITY_FLAGS = (FLAG_OK, FLAG_INTERP, FLAG_MISSING, FLAG_FAULT, FLAG_RANGE)
TRAINABLE_FLAGS = (FLAG_OK, FLAG_INTERP)   # only these reach model_table.csv
# IEC 61724-1 excludes interpolated, missing, out_of_range, and fault_suspect from PR_tc and clean baseline
SOILING_FLAGS = (FLAG_OK,)
# fault_suspect is excluded from normal soiling trends but retained as fault-event evidence
FAULT_EVIDENCE_FLAGS = (FLAG_FAULT,)

MAX_INTERP_GAP_H = 2     # <= 2 h interpolate, > 2 h missing
NIGHT_ELEVATION_DEG = 5.0   # night = solar elevation below this
NIGHT_POA_NOISE_WM2 = 5.0   # night POA readings below this are sensor noise -> 0.0

# fault_suspect (a): power < 0.05 kW while irradiance >= 300 W/m2 for >= 2 h in a row
FAULT_POWER_KW = 0.05
FAULT_IRR_WM2 = 300.0
FAULT_MIN_HOURS = 2
# fault_suspect (b): flat non-zero daytime power for >= FLATLINE_MIN_HOURS although
# irradiance changes by more than FLATLINE_IRR_SPREAD W/m2  (thresholds: proposed, confirm)
FLATLINE_MIN_HOURS = 3
FLATLINE_IRR_SPREAD = 50.0

# out_of_range bounds
RANGE_POA = (0.0, 1500.0)
RANGE_TEMP_C = (-15.0, 60.0)
RANGE_POWER_FACTOR = 1.2   # x PlantConfig.capacity_kwp

SPLIT_FRACTIONS = (0.70, 0.15, 0.15)


def plant() -> "PlantConfig":
    """Return the immutable plant configuration from solar_core."""
    if PlantConfig is None:  # pragma: no cover
        raise ImportError("solar_core is required: pip install -e packages/solar_core")
    return PlantConfig()
