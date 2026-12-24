"""Validate: reject a bad payload before it reaches the warehouse."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from .extract import HourlyRecord

TEMP_RANGE = (-20.0, 60.0)
HUMIDITY_RANGE = (0.0, 100.0)


@dataclass(slots=True)
class ValidationReport:
    rows_in: int = 0
    rows_out: int = 0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.errors

    def as_dict(self) -> dict:
        return {
            "rows_in": self.rows_in,
            "rows_out": self.rows_out,
            "errors": self.errors,
            "warnings": self.warnings,
            "ok": self.ok,
        }


def _parses(timestamp: str | None) -> bool:
    if not timestamp:
        return False
    try:
        datetime.fromisoformat(timestamp)
        return True
    except ValueError:
        return False


def validate(records: list[HourlyRecord], min_expected_rows: int = 1) -> tuple[list[HourlyRecord], ValidationReport]:
    """Drop unusable rows, keep the rest, and say exactly what was dropped."""
    report = ValidationReport(rows_in=len(records))
    if not records:
        report.errors.append("payload contained no hourly rows")
        return [], report

    seen: set[str] = set()
    clean: list[HourlyRecord] = []
    bad_timestamp = missing_temperature = out_of_range = duplicates = 0

    for record in records:
        if not _parses(record.observed_at):
            bad_timestamp += 1
            continue
        if record.temperature_c is None:
            missing_temperature += 1
            continue
        if not TEMP_RANGE[0] <= record.temperature_c <= TEMP_RANGE[1]:
            out_of_range += 1
            continue
        if record.humidity_pct is not None and not (
            HUMIDITY_RANGE[0] <= record.humidity_pct <= HUMIDITY_RANGE[1]
        ):
            out_of_range += 1
            continue
        if record.observed_at in seen:
            duplicates += 1
            continue
        seen.add(record.observed_at)
        clean.append(record)

    report.rows_out = len(clean)
    if bad_timestamp:
        report.warnings.append(f"dropped {bad_timestamp} rows with an unparseable timestamp")
    if missing_temperature:
        report.warnings.append(f"dropped {missing_temperature} rows with no temperature")
    if out_of_range:
        report.warnings.append(f"dropped {out_of_range} rows outside physical range")
    if duplicates:
        report.warnings.append(f"dropped {duplicates} duplicate timestamps")

    if report.rows_out < min_expected_rows:
        report.errors.append(
            f"only {report.rows_out} usable rows, expected at least {min_expected_rows}"
        )
    dropped_share = 1 - (report.rows_out / report.rows_in)
    if dropped_share > 0.5:
        report.errors.append(f"{dropped_share:.0%} of the payload was unusable - refusing to load")
    return clean, report
