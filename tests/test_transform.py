import json
from pathlib import Path

from weather_pipeline.config import Settings
from weather_pipeline.extract import OpenMeteoClient
from weather_pipeline.load import Warehouse
from weather_pipeline.transform import run_models

FIXTURE = Path(__file__).parent / "fixtures" / "open_meteo_cairo.json"


def build(tmp_path):
    city = Settings().city("cairo")
    warehouse = Warehouse(tmp_path / "wh.duckdb")
    warehouse.upsert(city, OpenMeteoClient._rows(json.loads(FIXTURE.read_text())), "run-1")
    run_models(warehouse)
    return warehouse, city


def test_models_build_all_three_layers(tmp_path):
    warehouse, _ = build(tmp_path)
    models = warehouse.query(
        "SELECT table_schema, table_name FROM information_schema.tables "
        "WHERE table_schema IN ('staging','mart') ORDER BY 1,2"
    )
    names = set(models["table_name"])
    assert {"hourly", "daily_weather", "monthly_weather"} <= names
    warehouse.close()


def test_daily_mart_only_keeps_complete_days(tmp_path):
    warehouse, city = build(tmp_path)
    daily = warehouse.query("SELECT * FROM mart.daily_weather WHERE city_id = ?", [city.city_id])
    assert len(daily) == 3
    assert (daily["hours_observed"] == 24).all()
    assert (daily["temp_max_c"] >= daily["temp_min_c"]).all()
    warehouse.close()


def test_monthly_rollup_has_one_row(tmp_path):
    warehouse, city = build(tmp_path)
    monthly = warehouse.query("SELECT * FROM mart.monthly_weather WHERE city_id = ?", [city.city_id])
    assert len(monthly) == 1
    assert monthly.iloc[0]["days_observed"] == 3
    warehouse.close()
