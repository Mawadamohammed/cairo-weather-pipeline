-- Staging: typed, de-duplicated hourly observations.
CREATE OR REPLACE VIEW staging.hourly AS
SELECT
    city_id,
    city_name,
    observed_at,
    CAST(observed_at AS DATE)                          AS observed_date,
    EXTRACT(hour FROM observed_at)                     AS hour_of_day,
    temperature_c,
    humidity_pct,
    precipitation_mm,
    wind_speed_kmh,
    weather_code,
    CASE WHEN precipitation_mm > 0 THEN TRUE ELSE FALSE END AS is_wet_hour,
    ingested_at,
    run_id
FROM raw.hourly_observations
QUALIFY ROW_NUMBER() OVER (PARTITION BY city_id, observed_at ORDER BY ingested_at DESC) = 1;
