INSERT INTO plants (
    plant_id, name, lat, lon, elevation_m, tz,
    capacity_kwp, inverter_ac_cap_kw, tilt_deg, azimuth_deg
) VALUES (
    'dka_01', 'DKA Solar Centre Site 14', -23.7618, 133.8748, 545.0, 'Australia/Darwin',
    5.4, 5.0, 20.0, 0.0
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
    azimuth_deg = EXCLUDED.azimuth_deg;
