# Warehouse report - Cairo

## Raw layer

| Metric | Value |
| --- | --- |
| Hourly rows | 1,296 |
| Days with data | 54 |
| First observation | 2026-11-01 00:00:00 |
| Last observation | 2026-12-24 23:00:00 |
| Ingest runs that wrote rows | 2 |
| Missing days inside the range | 0 |

## Monthly rollup

| city_id   | city_name   | month   |   days_observed |   temp_avg_c |   temp_min_c |   temp_max_c |   precipitation_total_mm |   humidity_avg_pct |   temp_avg_change_c |
|:----------|:------------|:--------|----------------:|-------------:|-------------:|-------------:|-------------------------:|-------------------:|--------------------:|
| cairo     | Cairo       | 2026-11 |              30 |         21   |         13   |         32.1 |                      2.5 |               58.6 |               nan   |
| cairo     | Cairo       | 2026-12 |              24 |         15.3 |          7.2 |         27.3 |                      2.7 |               56.1 |                -5.7 |

## Extremes

- Hottest day: **2026-11-02**, 32.1°C
- Coldest night: **2026-12-20**, 7.2°C
- Wettest day: **2026-12-02**, 2.1mm

![temperature_last_30_days](temperature_last_30_days.png)

![precipitation_last_30_days](precipitation_last_30_days.png)
