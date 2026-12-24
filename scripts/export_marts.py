"""Export the mart tables to CSV so the results are readable without DuckDB."""

from __future__ import annotations

from pathlib import Path

from weather_pipeline.config import Settings
from weather_pipeline.load import Warehouse

OUT = Path("data/exports")


def main() -> None:
    settings = Settings()
    warehouse = Warehouse(settings.warehouse_path)
    OUT.mkdir(parents=True, exist_ok=True)
    for table in ("daily_weather", "monthly_weather"):
        frame = warehouse.query(f"SELECT * FROM mart.{table} ORDER BY 1, 3")
        path = OUT / f"{table}.csv"
        frame.to_csv(path, index=False)
        print(f"{path}: {len(frame)} rows")
    runs = warehouse.query("SELECT * FROM raw.ingest_runs ORDER BY started_at")
    runs.to_csv(OUT / "ingest_runs.csv", index=False)
    print(f"{OUT / 'ingest_runs.csv'}: {len(runs)} rows")
    warehouse.close()


if __name__ == "__main__":
    main()
