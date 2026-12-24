from weather_pipeline.extract import HourlyRecord
from weather_pipeline.validate import validate


def record(ts="2026-12-19T00:00", temp=14.0, humidity=60.0):
    return HourlyRecord(
        observed_at=ts,
        temperature_c=temp,
        humidity_pct=humidity,
        precipitation_mm=0.0,
        wind_speed_kmh=8.0,
        weather_code=1,
    )


def test_clean_payload_passes():
    rows, report = validate([record(f"2026-12-19T{h:02d}:00") for h in range(24)])
    assert report.ok
    assert len(rows) == 24
    assert report.warnings == []


def test_missing_temperature_is_dropped_with_a_warning():
    rows, report = validate([record(), record("2026-12-19T01:00", temp=None)])
    assert report.ok
    assert len(rows) == 1
    assert "no temperature" in report.warnings[0]


def test_duplicate_timestamps_are_dropped():
    rows, report = validate([record(), record()])
    assert len(rows) == 1
    assert any("duplicate" in warning for warning in report.warnings)


def test_impossible_temperature_is_dropped():
    rows, report = validate([record(), record("2026-12-19T01:00", temp=400.0)])
    assert len(rows) == 1
    assert any("physical range" in warning for warning in report.warnings)


def test_bad_timestamp_is_dropped():
    rows, report = validate([record(ts="not-a-date"), record("2026-12-19T01:00")])
    assert len(rows) == 1
    assert any("timestamp" in warning for warning in report.warnings)


def test_empty_payload_is_an_error():
    _, report = validate([])
    assert not report.ok


def test_mostly_bad_payload_is_refused():
    rows = [record(f"2026-12-19T{h:02d}:00", temp=None) for h in range(10)]
    rows.append(record("2026-12-19T23:00"))
    _, report = validate(rows)
    assert not report.ok
    assert any("unusable" in error for error in report.errors)
