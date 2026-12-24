"""Settings: cities, endpoints, warehouse location."""

from __future__ import annotations

import os
from dataclasses import dataclass

FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

HOURLY_VARIABLES = (
    "temperature_2m",
    "relative_humidity_2m",
    "precipitation",
    "wind_speed_10m",
    "weather_code",
)


@dataclass(frozen=True, slots=True)
class City:
    city_id: str
    name: str
    latitude: float
    longitude: float
    timezone: str


CITIES: dict[str, City] = {
    "cairo": City("cairo", "Cairo", 30.0444, 31.2357, "Africa/Cairo"),
    "alexandria": City("alexandria", "Alexandria", 31.2001, 29.9187, "Africa/Cairo"),
    "aswan": City("aswan", "Aswan", 24.0889, 32.8998, "Africa/Cairo"),
}


@dataclass(frozen=True, slots=True)
class Settings:
    warehouse_path: str = os.environ.get("WAREHOUSE_PATH", "data/warehouse.duckdb")
    reports_dir: str = os.environ.get("REPORTS_DIR", "reports")
    request_timeout: float = float(os.environ.get("REQUEST_TIMEOUT", "30"))
    max_retries: int = int(os.environ.get("MAX_RETRIES", "3"))
    user_agent: str = os.environ.get(
        "USER_AGENT", "weather-pipeline/1.0 (+https://github.com/Mawadamohammed)"
    )

    def city(self, name: str) -> City:
        try:
            return CITIES[name.lower()]
        except KeyError as exc:
            raise SystemExit(f"unknown city {name!r}; choose from {sorted(CITIES)}") from exc
