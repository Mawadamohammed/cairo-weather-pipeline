import json
from pathlib import Path

from weather_pipeline.config import Settings
from weather_pipeline.extract import OpenMeteoClient
from weather_pipeline.load import Warehouse

FIXTURE = Path(__file__).parent / "fixtures" / "open_meteo_cairo.json"


def rows():
    return OpenMeteoClient._rows(json.loads(FIXTURE.read_text()))


def test_upsert_is_idempotent(tmp_path):
    city = Settings().city("cairo")
    warehouse = Warehouse(tmp_path / "wh.duckdb")
    assert warehouse.upsert(city, rows(), "run-1") == 72
    assert warehouse.upsert(city, rows(), "run-2") == 72
    assert warehouse.row_count(city) == 72
    warehouse.close()


def test_watermark_tracks_the_latest_observation(tmp_path):
    city = Settings().city("cairo")
    warehouse = Warehouse(tmp_path / "wh.duckdb")
    assert warehouse.watermark(city) is None
    warehouse.upsert(city, rows(), "run-1")
    assert str(warehouse.watermark(city)).startswith("2026-12-21 23:00")
    warehouse.close()


def test_run_bookkeeping(tmp_path):
    from datetime import datetime, timezone

    city = Settings().city("cairo")
    warehouse = Warehouse(tmp_path / "wh.duckdb")
    warehouse.start_run("run-1", city, "backfill", datetime.now(timezone.utc).replace(tzinfo=None))
    warehouse.finish_run("run-1", 72, 72, "success", "ok")
    frame = warehouse.query("SELECT * FROM raw.ingest_runs")
    assert frame.iloc[0]["status"] == "success"
    assert frame.iloc[0]["rows_loaded"] == 72
    warehouse.close()
