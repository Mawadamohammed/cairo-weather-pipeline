from pathlib import Path

from weather_pipeline.flows import ingest_flow

FIXTURES = Path(__file__).parent / "fixtures"


def test_flow_runs_end_to_end_on_fixtures(tmp_path):
    summary = ingest_flow(
        city_name="cairo",
        mode="backfill",
        source="fixture",
        fixtures_dir=str(FIXTURES),
        warehouse_path=str(tmp_path / "wh.duckdb"),
        reports_dir=str(tmp_path / "reports"),
    )
    assert summary["rows_extracted"] == 72
    assert summary["rows_loaded"] == 72
    assert summary["rows_after"] == 72
    assert summary["new_rows"] == 72
    assert "02_daily.sql" in summary["models"]
    assert Path(summary["report"]).exists()
    assert (tmp_path / "reports" / "warehouse_report.md").read_text().startswith("# Warehouse report")


def test_second_run_adds_nothing_new(tmp_path):
    kwargs = dict(
        city_name="cairo",
        mode="backfill",
        source="fixture",
        fixtures_dir=str(FIXTURES),
        warehouse_path=str(tmp_path / "wh.duckdb"),
        reports_dir=str(tmp_path / "reports"),
    )
    ingest_flow(**kwargs)
    second = ingest_flow(**kwargs)
    assert second["rows_after"] == 72
    assert second["new_rows"] == 0
