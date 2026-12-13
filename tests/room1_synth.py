"""Synthetic raw files with the layout of the real DKASC / Open-Meteo files (tests only)."""
import numpy as np
import pandas as pd

OFFSET = pd.Timedelta(hours=9.5)
SITE_COLS = ["timestamp", "Active_Energy_Delivered_Received", "Current_Phase_Average",
             "Active_Power", "Performance_Ratio", "Wind_Speed", "Weather_Temperature_Celsius",
             "Weather_Relative_Humidity", "Global_Horizontal_Radiation",
             "Diffuse_Horizontal_Radiation", "Wind_Direction", "Weather_Daily_Rainfall",
             "Radiation_Global_Tilted", "Radiation_Diffuse_Tilted"]

START = pd.Timestamp("2023-01-01 00:00")          # UTC, first Open-Meteo hour
N_DAYS = 40
SHORT_GAP_HOUR = pd.Timestamp("2023-01-10 05:00")             # 1 h  -> interpolated
LONG_GAP_HOURS = pd.date_range("2023-01-15 04:00", periods=5, freq="1h")   # 5 h -> missing
FAULT_HOURS = pd.date_range("2023-01-20 03:00", periods=2, freq="1h")      # sun, no power
FLAT_HOURS = pd.date_range("2023-01-24 23:00", periods=4, freq="1h")       # constant 3.0 kW, sun changes
RANGE_HOUR = pd.Timestamp("2023-01-12 04:00")                              # 7.5 kW > 6.48 kW
NIGHT_NOISE_HOURS = pd.date_range("2023-01-08 18:00", periods=3, freq="1h")  # local 03:30-05:30


def sun(utc_times):
    """Clear-sky-like GHI (W/m2) as a function of UTC time (local solar day)."""
    lh = ((pd.DatetimeIndex(utc_times) + OFFSET).hour
          + (pd.DatetimeIndex(utc_times) + OFFSET).minute / 60).to_numpy()
    return np.clip(np.sin(np.pi * (lh - 6) / 12), 0, None) * 900


def hour_mean_sun(t):
    """Open-Meteo radiation = mean of the PRECEDING hour, labelled at the hour end."""
    return np.mean([sun(pd.DatetimeIndex(t) - pd.Timedelta(minutes=5 * k)) for k in range(12)], axis=0)


def make_openmeteo(path, with_meta=True):
    t = pd.date_range(START, periods=N_DAYS * 24, freq="1h")
    g = hour_mean_sun(t)
    df = pd.DataFrame({
        "time": t.strftime("%Y-%m-%dT%H:%M"),
        "shortwave_radiation (W/m²)": g,
        "direct_normal_irradiance (W/m²)": g * 0.8,
        "diffuse_radiation (W/m²)": g * 0.15,
        "cloud_cover (%)": 20.0,
        "temperature_2m (°C)": 25 + 5 * np.sin(np.arange(len(t)) / 24 * 2 * np.pi),
        "wind_speed_10m (km/h)": 10.0,
    })
    body = df.to_csv(index=False)
    meta = ("latitude,longitude,elevation,utc_offset_seconds,timezone,timezone_abbreviation\n"
            "-23.7,133.8,545.0,0,GMT,GMT\n\n") if with_meta else ""
    path.write_text(meta + body, encoding="utf-8")
    return path


def make_site(path, glue=True):
    """5-minute LOCAL-time site file, with outages, a fault and one glued line."""
    utc = pd.date_range(START + pd.Timedelta(minutes=5), periods=N_DAYS * 288, freq="5min")
    keep = np.ones(len(utc), bool)
    # outages are defined on hour-ENDING labels: hour h covers (h-1h, h]
    for h in [SHORT_GAP_HOUR, *LONG_GAP_HOURS]:
        keep &= ~((utc > h - pd.Timedelta(hours=1)) & (utc <= h))
    utc = utc[keep]
    ghi = sun(utc)
    power = ghi * 0.005                                   # kW (max ~4.5, like the real plant)
    for h in FAULT_HOURS:
        power[(utc > h - pd.Timedelta(hours=1)) & (utc <= h)] = 0.0
    def hours(hs):
        m = np.zeros(len(utc), bool)
        for h in hs:
            m |= (utc > h - pd.Timedelta(hours=1)) & (utc <= h)
        return m

    power[hours(FLAT_HOURS)] = 3.0
    power[hours([RANGE_HOUR])] = 7.5
    power[hours(NIGHT_NOISE_HOURS)] = -0.004          # inverter standby draw
    poa_noise = hours(NIGHT_NOISE_HOURS)
    local = utc + OFFSET
    rain_inc = np.zeros(len(utc))
    rain_inc[np.flatnonzero(local.strftime("%Y-%m-%d %H:%M") == "2023-01-05 12:00")] = 2.0
    day = local.normalize()
    rain = pd.Series(rain_inc).groupby(day.values).cumsum().to_numpy()   # resets each local day
    df = pd.DataFrame({
        "timestamp": '"' + local.strftime("%Y-%m-%d %H:%M:%S") + '"',
        "Active_Energy_Delivered_Received": np.cumsum(power) / 12,
        "Current_Phase_Average": power * 1.5,
        "Active_Power": power,
        "Performance_Ratio": np.where(ghi > 100, 80.0, np.nan),
        "Wind_Speed": np.nan,
        "Weather_Temperature_Celsius": 25.0,
        "Weather_Relative_Humidity": 40.0,
        "Global_Horizontal_Radiation": ghi,
        "Diffuse_Horizontal_Radiation": ghi * 0.15,
        "Wind_Direction": "N",
        "Weather_Daily_Rainfall": rain,
        "Radiation_Global_Tilted": np.where(poa_noise, 2.0, ghi * 1.05),
        "Radiation_Diffuse_Tilted": ghi * 0.15,
    })[SITE_COLS]
    lines = df.to_csv(index=False, header=False, quoting=3).splitlines()  # QUOTE_NONE, ts already quoted
    if glue:  # glue a truncated (10 of 14 fields) record onto the next record, like the real line
        i = 3000
        trunc = ",".join(lines[i].split(",")[:10])
        lines[i:i + 2] = [trunc + lines[i + 1]]
    path.write_text(",".join(SITE_COLS) + "\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path, len(df)


def make_openmeteo_canonical(path):
    """Same weather in the canonical form used by data/raw/open_meteo_dka_2023_2025.csv."""
    t = pd.date_range(START, periods=N_DAYS * 24, freq="1h", tz="UTC")
    g = hour_mean_sun(t.tz_localize(None))
    df = pd.DataFrame({
        "ts_utc": t.strftime("%Y-%m-%d %H:%M:%S+00:00"),
        "ghi_wm2": g, "dni_wm2": g * 0.8, "dhi_wm2": g * 0.15,
        "temp_ambient_c": 25 + 5 * np.sin(np.arange(len(t)) / 24 * 2 * np.pi),
        "wind_speed_ms": 10.0 / 3.6, "cloud_cover_pct": 20.0,
    })
    df.to_csv(path, index=False)
    return path
