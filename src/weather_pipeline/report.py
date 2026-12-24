"""Report: warehouse quality and a readable summary of what landed."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

from .load import Warehouse  # noqa: E402


def coverage(warehouse: Warehouse, city_id: str) -> dict:
    row = warehouse.query(
        """
        SELECT
            COUNT(*)                          AS rows,
            COUNT(DISTINCT observed_date)      AS days_with_data,
            MIN(observed_at)                  AS first_observed,
            MAX(observed_at)                  AS last_observed,
            COUNT(DISTINCT run_id)             AS ingest_runs
        FROM staging.hourly
        WHERE city_id = ?
        """,
        [city_id],
    ).iloc[0]
    return {key: row[key] for key in row.index}


def missing_days(warehouse: Warehouse, city_id: str) -> int:
    result = warehouse.query(
        """
        WITH bounds AS (
            SELECT MIN(observed_date) AS lo, MAX(observed_date) AS hi
            FROM staging.hourly WHERE city_id = ?
        ),
        calendar AS (
            SELECT UNNEST(GENERATE_SERIES(lo, hi, INTERVAL 1 DAY))::DATE AS day FROM bounds
        )
        SELECT COUNT(*) AS missing
        FROM calendar
        WHERE day NOT IN (SELECT observed_date FROM staging.hourly WHERE city_id = ?)
        """,
        [city_id, city_id],
    )
    return int(result.iloc[0]["missing"])


def build_report(warehouse: Warehouse, city_id: str, city_name: str, reports_dir: str | Path) -> Path:
    reports_dir = Path(reports_dir)
    reports_dir.mkdir(parents=True, exist_ok=True)

    stats = coverage(warehouse, city_id)
    gaps = missing_days(warehouse, city_id)
    daily = warehouse.query(
        "SELECT * FROM mart.daily_weather WHERE city_id = ? ORDER BY observed_date", [city_id]
    )
    monthly = warehouse.query(
        "SELECT * FROM mart.monthly_weather WHERE city_id = ? ORDER BY month", [city_id]
    )

    figures: list[Path] = []
    if not daily.empty:
        recent = daily.tail(30)
        fig, ax = plt.subplots(figsize=(9, 4.2))
        ax.fill_between(recent["observed_date"], recent["temp_min_c"], recent["temp_max_c"],
                        color="#f59e0b", alpha=0.35, label="Daily min-max")
        ax.plot(recent["observed_date"], recent["temp_avg_c"], color="#b45309", linewidth=1.6,
                label="Daily average")
        ax.set_title(f"{city_name}: temperature, last {len(recent)} complete days")
        ax.set_ylabel("°C")
        ax.legend(frameon=False, fontsize=8)
        ax.grid(alpha=0.25)
        fig.autofmt_xdate(rotation=30)
        fig.tight_layout()
        path = reports_dir / "temperature_last_30_days.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        figures.append(path)

        fig, ax = plt.subplots(figsize=(9, 3.2))
        ax.bar(recent["observed_date"], recent["precipitation_total_mm"], color="#0284c7")
        ax.set_title(f"{city_name}: daily precipitation, last {len(recent)} complete days")
        ax.set_ylabel("mm")
        ax.grid(axis="y", alpha=0.25)
        fig.autofmt_xdate(rotation=30)
        fig.tight_layout()
        path = reports_dir / "precipitation_last_30_days.png"
        fig.savefig(path, dpi=150)
        plt.close(fig)
        figures.append(path)

    lines = [f"# Warehouse report - {city_name}", ""]
    lines.append("## Raw layer")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("| --- | --- |")
    lines.append(f"| Hourly rows | {stats['rows']:,} |")
    lines.append(f"| Days with data | {stats['days_with_data']} |")
    lines.append(f"| First observation | {stats['first_observed']} |")
    lines.append(f"| Last observation | {stats['last_observed']} |")
    lines.append(f"| Ingest runs that wrote rows | {stats['ingest_runs']} |")
    lines.append(f"| Missing days inside the range | {gaps} |")
    lines.append("")
    lines.append("## Monthly rollup")
    lines.append("")
    if monthly.empty:
        lines.append("_No complete days yet._")
    else:
        table = monthly.copy()
        table["month"] = table["month"].astype(str).str[:7]
        lines.append(table.to_markdown(index=False))
    lines.append("")
    if not daily.empty:
        lines.append("## Extremes")
        lines.append("")
        hottest = daily.loc[daily["temp_max_c"].idxmax()]
        coldest = daily.loc[daily["temp_min_c"].idxmin()]
        wettest = daily.loc[daily["precipitation_total_mm"].idxmax()]
        lines.append(
            f"- Hottest day: **{str(hottest['observed_date'])[:10]}**, {hottest['temp_max_c']}°C"
        )
        lines.append(
            f"- Coldest night: **{str(coldest['observed_date'])[:10]}**, {coldest['temp_min_c']}°C"
        )
        lines.append(
            f"- Wettest day: **{str(wettest['observed_date'])[:10]}**, "
            f"{wettest['precipitation_total_mm']}mm"
        )
        lines.append("")
    for figure in figures:
        lines.append(f"![{figure.stem}]({figure.name})")
        lines.append("")

    path = reports_dir / "warehouse_report.md"
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def latest_run_summary(warehouse: Warehouse) -> pd.DataFrame:
    return warehouse.query(
        "SELECT run_id, city_id, mode, status, rows_extracted, rows_loaded, "
        "started_at, finished_at FROM raw.ingest_runs ORDER BY started_at DESC LIMIT 5"
    )
