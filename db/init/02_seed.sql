INSERT INTO plants (
    plant_id, name, lat, lon, elevation_m, tz,
    capacity_kwp, inverter_ac_cap_kw, tilt_deg, azimuth_deg,
    gamma, calibration_factor, ref_temp_c, night_threshold_kw
) VALUES (
    'dka_01', 'DKA Solar Centre Site 14', -23.7618, 133.8748, 545.0, 'Australia/Darwin',
    5.4, 5.0, 20.0, 0.0,
    -0.004, 0.92, 25.0, 0.1
)
ON CONFLICT (plant_id) DO UPDATE SET
    name = EXCLUDED.name,
    lat = EXCLUDED.lat,
    lon = EXCLUDED.lon,
    elevation_m = EXCLUDED.elevation_m,
    tz = EXCLUDED.tz,
    capacity_kwp = EXCLUDED.capacity_kwp,
    inverter_ac_cap_kw = EXCLUDED.inverter_ac_cap_kw,
    tilt_deg = EXCLUDED.tilt_deg,
    azimuth_deg = EXCLUDED.azimuth_deg,
    gamma = EXCLUDED.gamma,
    calibration_factor = EXCLUDED.calibration_factor,
    ref_temp_c = EXCLUDED.ref_temp_c,
    night_threshold_kw = EXCLUDED.night_threshold_kw;
