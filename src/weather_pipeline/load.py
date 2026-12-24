"""Load: DuckDB warehouse with an idempotent upsert and a watermark."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import duckdb

from .config import City
from .extract import HourlyRecord

SCHEMA = """
CREATE SCHEMA IF NOT EXISTS raw;
CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS mart;

CREATE TABLE IF NOT EXISTS raw.hourly_observations (
    city_id          TEXT      NOT NULL,
    city_name        TEXT      NOT NULL,
    observed_at      TIMESTAMP NOT NULL,
    temperature_c    DOUBLE,
    humidity_pct     DOUBLE,
    precipitation_mm DOUBLE,
    wind_speed_kmh   DOUBLE,
    weather_code     INTEGER,
    ingested_at      TIMESTAMP NOT NULL,
    run_id           TEXT      NOT NULL,
    PRIMARY KEY (city_id, observed_at)
);

CREATE TABLE IF NOT EXISTS raw.ingest_runs (
    run_id        TEXT PRIMARY KEY,
    city_id       TEXT NOT NULL,
    mode          TEXT NOT NULL,
    started_at    TIMESTAMP NOT NULL,
    finished_at   TIMESTAMP,
    rows_extracted INTEGER,
    rows_loaded   INTEGER,
    status        TEXT,
    notes         TEXT
);
"""


class Warehouse:
    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = duckdb.connect(str(self.path))
        self.conn.execute(SCHEMA)

    # -- raw layer ---------------------------------------------------------
    def upsert(self, city: City, records: list[HourlyRecord], run_id: str) -> int:
        if not records:
            return 0
        ingested_at = datetime.now(timezone.utc).replace(tzinfo=None)
        self.conn.executemany(
            "INSERT OR REPLACE INTO raw.hourly_observations VALUES (?,?,?,?,?,?,?,?,?,?)",
            [
                (
                    city.city_id,
                    city.name,
                    record.observed_at,
                    record.temperature_c,
                    record.humidity_pct,
                    record.precipitation_mm,
                    record.wind_speed_kmh,
                    record.weather_code,
                    ingested_at,
                    run_id,
                )
                for record in records
            ],
        )
        return len(records)

    def watermark(self, city: City) -> datetime | None:
        row = self.conn.execute(
            "SELECT MAX(observed_at) FROM raw.hourly_observations WHERE city_id = ?",
            [city.city_id],
        ).fetchone()
        return row[0] if row and row[0] else None

    def row_count(self, city: City | None = None) -> int:
        if city is None:
            return int(self.conn.execute("SELECT COUNT(*) FROM raw.hourly_observations").fetchone()[0])
        return int(
            self.conn.execute(
                "SELECT COUNT(*) FROM raw.hourly_observations WHERE city_id = ?", [city.city_id]
            ).fetchone()[0]
        )

    # -- run bookkeeping ---------------------------------------------------
    def start_run(self, run_id: str, city: City, mode: str, started_at: datetime) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO raw.ingest_runs VALUES (?,?,?,?,?,?,?,?,?)",
            [run_id, city.city_id, mode, started_at, None, None, None, "running", None],
        )

    def finish_run(
        self,
        run_id: str,
        rows_extracted: int,
        rows_loaded: int,
        status: str,
        notes: str = "",
    ) -> None:
        self.conn.execute(
            "UPDATE raw.ingest_runs SET finished_at = ?, rows_extracted = ?, rows_loaded = ?, "
            "status = ?, notes = ? WHERE run_id = ?",
            [datetime.now(timezone.utc).replace(tzinfo=None), rows_extracted, rows_loaded, status, notes, run_id],
        )

    def query(self, sql: str, params: list | None = None):
        return self.conn.execute(sql, params or []).fetchdf()

    def close(self) -> None:
        self.conn.close()
