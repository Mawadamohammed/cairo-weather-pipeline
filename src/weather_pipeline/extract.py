"""Extract: Open-Meteo hourly observations, with retries and a fixture mode."""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import requests

from .config import ARCHIVE_URL, FORECAST_URL, HOURLY_VARIABLES, City, Settings

logger = logging.getLogger(__name__)

RETRY_STATUS = {429, 500, 502, 503, 504}


@dataclass(slots=True)
class HourlyRecord:
    observed_at: str  # local ISO timestamp, 'YYYY-MM-DDTHH:MM'
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None
    weather_code: int | None


class OpenMeteoClient:
    """Two endpoints, one shape: past days (forecast API) and history (archive API)."""

    def __init__(self, settings: Settings, session: requests.Session | None = None) -> None:
        self.settings = settings
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": settings.user_agent})
        self.requests_made = 0
        self.retries = 0

    def _get(self, url: str, params: dict) -> dict:
        last_error: Exception | None = None
        for attempt in range(self.settings.max_retries + 1):
            try:
                response = self.session.get(url, params=params, timeout=self.settings.request_timeout)
                self.requests_made += 1
                if response.status_code in RETRY_STATUS and attempt < self.settings.max_retries:
                    wait = 2**attempt
                    self.retries += 1
                    logger.warning("HTTP %s from %s, retrying in %ss", response.status_code, url, wait)
                    time.sleep(wait)
                    continue
                response.raise_for_status()
                return response.json()
            except requests.RequestException as exc:
                last_error = exc
                if attempt >= self.settings.max_retries:
                    break
                wait = 2**attempt
                self.retries += 1
                logger.warning("request failed (%s), retrying in %ss", exc, wait)
                time.sleep(wait)
        raise RuntimeError(f"could not fetch {url}: {last_error}") from last_error

    @staticmethod
    def _rows(payload: dict) -> list[HourlyRecord]:
        hourly = payload.get("hourly") or {}
        times = hourly.get("time") or []
        columns = {
            "temperature_c": hourly.get("temperature_2m") or [],
            "humidity_pct": hourly.get("relative_humidity_2m") or [],
            "precipitation_mm": hourly.get("precipitation") or [],
            "wind_speed_kmh": hourly.get("wind_speed_10m") or [],
            "weather_code": hourly.get("weather_code") or [],
        }

        def at(values: list, index: int):
            return values[index] if index < len(values) else None

        return [
            HourlyRecord(
                observed_at=times[i],
                temperature_c=at(columns["temperature_c"], i),
                humidity_pct=at(columns["humidity_pct"], i),
                precipitation_mm=at(columns["precipitation_mm"], i),
                wind_speed_kmh=at(columns["wind_speed_kmh"], i),
                weather_code=at(columns["weather_code"], i),
            )
            for i in range(len(times))
        ]

    def fetch_recent(self, city: City, past_days: int = 7, forecast_days: int = 1) -> list[HourlyRecord]:
        payload = self._get(
            FORECAST_URL,
            {
                "latitude": city.latitude,
                "longitude": city.longitude,
                "hourly": ",".join(HOURLY_VARIABLES),
                "timezone": city.timezone,
                "past_days": past_days,
                "forecast_days": forecast_days,
            },
        )
        return self._rows(payload)

    def fetch_range(self, city: City, start: date, end: date) -> list[HourlyRecord]:
        payload = self._get(
            ARCHIVE_URL,
            {
                "latitude": city.latitude,
                "longitude": city.longitude,
                "hourly": ",".join(HOURLY_VARIABLES),
                "timezone": city.timezone,
                "start_date": start.isoformat(),
                "end_date": end.isoformat(),
            },
        )
        return self._rows(payload)


class FixtureClient:
    """Same interface, reads a saved API response. Used by tests and CI."""

    def __init__(self, fixtures_dir: str | Path) -> None:
        self.fixtures_dir = Path(fixtures_dir)
        self.requests_made = 0
        self.retries = 0

    def _load(self) -> list[HourlyRecord]:
        path = self.fixtures_dir / "open_meteo_cairo.json"
        self.requests_made += 1
        return OpenMeteoClient._rows(json.loads(path.read_text(encoding="utf-8")))

    def fetch_recent(self, city: City, past_days: int = 7, forecast_days: int = 1):
        return self._load()

    def fetch_range(self, city: City, start: date, end: date):
        return self._load()


def date_range(start: date, end: date) -> list[date]:
    return [start + timedelta(days=offset) for offset in range((end - start).days + 1)]
