"""Prefect orchestration: extract -> validate -> load -> transform -> report.

Each task takes primitives and builds what it needs, so a flow run can be
retried, observed and replayed without carrying live connections between tasks.
"""

from __future__ import annotations

import uuid
from dataclasses import asdict
from datetime import date, datetime, timedelta, timezone

from prefect import flow, task
from prefect.logging import get_run_logger

from .config import Settings
from .extract import FixtureClient, HourlyRecord, OpenMeteoClient
from .load import Warehouse
from .report import build_report
from .transform import run_models
from .validate import validate


def _as_dicts(records: list[HourlyRecord]) -> list[dict]:
    return [asdict(record) for record in records]


def _from_dicts(rows: list[dict]) -> list[HourlyRecord]:
    return [HourlyRecord(**row) for row in rows]


@task(retries=2, retry_delay_seconds=5, log_prints=True)
def extract_task(
    city_name: str,
    mode: str,
    start: str | None,
    end: str | None,
    past_days: int,
    source: str,
    fixtures_dir: str,
) -> dict:
    logger = get_run_logger()
    settings = Settings()
    city = settings.city(city_name)
    client = FixtureClient(fixtures_dir) if source == "fixture" else OpenMeteoClient(settings)

    if mode == "backfill":
        end_date = date.fromisoformat(end) if end else date.today() - timedelta(days=1)
        start_date = date.fromisoformat(start) if start else end_date - timedelta(days=59)
        logger.info("backfill %s from %s to %s", city.name, start_date, end_date)
        records = client.fetch_range(city, start_date, end_date)
    else:
        logger.info("incremental pull for %s, last %s days", city.name, past_days)
        records = client.fetch_recent(city, past_days=past_days)

    logger.info("extracted %s hourly rows (%s API calls)", len(records), client.requests_made)
    return {
        "rows": _as_dicts(records),
        "requests_made": client.requests_made,
        "retries": client.retries,
    }


@task(log_prints=True)
def validate_task(payload: dict) -> dict:
    logger = get_run_logger()
    records = _from_dicts(payload["rows"])
    clean, report = validate(records)
    for warning in report.warnings:
        logger.warning(warning)
    if not report.ok:
        for error in report.errors:
            logger.error(error)
        raise ValueError("validation failed: " + "; ".join(report.errors))
    logger.info("validated %s/%s rows", report.rows_out, report.rows_in)
    return {"rows": _as_dicts(clean), "report": report.as_dict()}


@task
def load_task(city_name: str, rows: list[dict], run_id: str, warehouse_path: str) -> int:
    settings = Settings()
    city = settings.city(city_name)
    warehouse = Warehouse(warehouse_path or settings.warehouse_path)
    try:
        return warehouse.upsert(city, _from_dicts(rows), run_id)
    finally:
        warehouse.close()


@task
def transform_task(warehouse_path: str) -> list[str]:
    settings = Settings()
    warehouse = Warehouse(warehouse_path or settings.warehouse_path)
    try:
        return run_models(warehouse)
    finally:
        warehouse.close()


@task
def report_task(city_name: str, warehouse_path: str, reports_dir: str) -> str:
    settings = Settings()
    city = settings.city(city_name)
    warehouse = Warehouse(warehouse_path or settings.warehouse_path)
    try:
        return str(build_report(warehouse, city.city_id, city.name, reports_dir))
    finally:
        warehouse.close()


@flow(name="weather-ingest", log_prints=True)
def ingest_flow(
    city_name: str = "cairo",
    mode: str = "incremental",
    start: str | None = None,
    end: str | None = None,
    past_days: int = 7,
    source: str = "api",
    fixtures_dir: str = "tests/fixtures",
    warehouse_path: str = "",
    reports_dir: str = "",
) -> dict:
    """Pull weather data for one city and refresh the marts.

    mode=backfill  - historical range from the archive API (start/end, default last 60 days)
    mode=incremental - re-pull the last N days; the upsert makes the overlap harmless
    """
    logger = get_run_logger()
    settings = Settings()
    city = settings.city(city_name)
    warehouse_path = warehouse_path or settings.warehouse_path
    reports_dir = reports_dir or settings.reports_dir
    run_id = f"{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{uuid.uuid4().hex[:6]}"

    warehouse = Warehouse(warehouse_path)
    before_watermark = warehouse.watermark(city)
    rows_before = warehouse.row_count(city)
    warehouse.start_run(run_id, city, mode, datetime.now(timezone.utc).replace(tzinfo=None))
    warehouse.close()

    payload = extract_task(city_name, mode, start, end, past_days, source, fixtures_dir)
    validated = validate_task(payload)
    loaded = load_task(city_name, validated["rows"], run_id, warehouse_path)
    models = transform_task(warehouse_path)
    report_path = report_task(city_name, warehouse_path, reports_dir)

    warehouse = Warehouse(warehouse_path)
    rows_after = warehouse.row_count(city)
    watermark = warehouse.watermark(city)
    warehouse.finish_run(
        run_id,
        rows_extracted=len(payload["rows"]),
        rows_loaded=loaded,
        status="success",
        notes=f"watermark_before={before_watermark}",
    )
    warehouse.close()

    summary = {
        "run_id": run_id,
        "city": city.name,
        "mode": mode,
        "rows_extracted": len(payload["rows"]),
        "rows_valid": validated["report"]["rows_out"],
        "rows_loaded": loaded,
        "rows_before": rows_before,
        "rows_after": rows_after,
        "new_rows": rows_after - rows_before,
        "watermark_before": str(before_watermark),
        "watermark_after": str(watermark),
        "models": models,
        "report": report_path,
        "api_calls": payload["requests_made"],
        "retries": payload["retries"],
    }
    logger.info("done: %s", summary)
    return summary
