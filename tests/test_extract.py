import json
from pathlib import Path

import pytest

from weather_pipeline import extract as extract_module
from weather_pipeline.config import Settings
from weather_pipeline.extract import FixtureClient, OpenMeteoClient

FIXTURE = Path(__file__).parent / "fixtures" / "open_meteo_cairo.json"


def test_rows_parse_the_api_shape():
    payload = json.loads(FIXTURE.read_text())
    rows = OpenMeteoClient._rows(payload)
    assert len(rows) == 72
    assert rows[0].observed_at == "2026-12-19T00:00"
    assert rows[0].temperature_c is not None
    assert all(0 <= row.humidity_pct <= 100 for row in rows)


def test_rows_tolerate_short_columns():
    payload = {"hourly": {"time": ["2026-12-19T00:00", "2026-12-19T01:00"], "temperature_2m": [12.5]}}
    rows = OpenMeteoClient._rows(payload)
    assert len(rows) == 2
    assert rows[1].temperature_c is None


class FakeResponse:
    def __init__(self, status_code, payload=None):
        self.status_code = status_code
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise extract_module.requests.HTTPError(str(self.status_code))


class FakeSession:
    def __init__(self, responses):
        self.headers = {}
        self.responses = list(responses)
        self.calls = 0

    def get(self, url, params=None, timeout=None):
        self.calls += 1
        return self.responses.pop(0)


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr(extract_module.time, "sleep", lambda seconds: None)


def test_client_retries_then_succeeds():
    payload = json.loads(FIXTURE.read_text())
    session = FakeSession([FakeResponse(503), FakeResponse(200, payload)])
    client = OpenMeteoClient(Settings(), session=session)
    rows = client.fetch_range(client.settings.city("cairo"), __import__("datetime").date(2026, 12, 19), __import__("datetime").date(2026, 12, 21))
    assert len(rows) == 72
    assert client.retries == 1


def test_client_gives_up():
    session = FakeSession([FakeResponse(500), FakeResponse(500), FakeResponse(500), FakeResponse(500)])
    client = OpenMeteoClient(Settings(max_retries=2), session=session)
    with pytest.raises(RuntimeError):
        client.fetch_recent(client.settings.city("cairo"))


def test_fixture_client_matches_api_shape():
    rows = FixtureClient(FIXTURE.parent).fetch_recent(Settings().city("cairo"))
    assert len(rows) == 72
