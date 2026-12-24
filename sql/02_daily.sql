-- Mart: one row per city per day.
CREATE OR REPLACE TABLE mart.daily_weather AS
SELECT
    city_id,
    city_name,
    observed_date,
    COUNT(*)                                        AS hours_observed,
    ROUND(MIN(temperature_c), 1)                    AS temp_min_c,
    ROUND(MAX(temperature_c), 1)                    AS temp_max_c,
    ROUND(AVG(temperature_c), 1)                    AS temp_avg_c,
    ROUND(AVG(humidity_pct), 1)                     AS humidity_avg_pct,
    ROUND(SUM(precipitation_mm), 1)                 AS precipitation_total_mm,
    ROUND(MAX(wind_speed_kmh), 1)                   AS wind_max_kmh,
    SUM(CASE WHEN is_wet_hour THEN 1 ELSE 0 END)    AS wet_hours,
    MAX(weather_code)                               AS weather_code
FROM staging.hourly
GROUP BY 1, 2, 3
HAVING COUNT(*) = 24;   -- only complete days reach the mart
