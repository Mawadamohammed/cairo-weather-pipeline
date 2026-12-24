-- Mart: monthly rollup with a month-over-month temperature delta.
CREATE OR REPLACE TABLE mart.monthly_weather AS
WITH monthly AS (
    SELECT
        city_id,
        city_name,
        DATE_TRUNC('month', observed_date)          AS month,
        COUNT(*)                                    AS days_observed,
        ROUND(AVG(temp_avg_c), 1)                   AS temp_avg_c,
        ROUND(MIN(temp_min_c), 1)                   AS temp_min_c,
        ROUND(MAX(temp_max_c), 1)                   AS temp_max_c,
        ROUND(SUM(precipitation_total_mm), 1)       AS precipitation_total_mm,
        ROUND(AVG(humidity_avg_pct), 1)             AS humidity_avg_pct
    FROM mart.daily_weather
    GROUP BY 1, 2, 3
)
SELECT
    *,
    ROUND(temp_avg_c - LAG(temp_avg_c) OVER (PARTITION BY city_id ORDER BY month), 1)
        AS temp_avg_change_c
FROM monthly
ORDER BY city_id, month;
