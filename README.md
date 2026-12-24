# Cairo weather pipeline

[![CI](https://github.com/Mawadamohammed/cairo-weather-pipeline/actions/workflows/ci.yml/badge.svg)](https://github.com/Mawadamohammed/cairo-weather-pipeline/actions/workflows/ci.yml)

An incremental data pipeline: hourly weather observations from a public API land in a
DuckDB warehouse through validation, get modelled into daily and monthly marts with SQL,
and are orchestrated by Prefect. Tests, CI and Docker are part of the deliverable, not an
afterthought.

It is small on purpose - one city, one API - so the engineering is visible instead of
buried under infrastructure.

## Architecture

```mermaid
flowchart LR
    A[Open-Meteo API<br/>hourly observations] -->|extract<br/>retries + backoff| B[Validate<br/>drop bad rows, report why]
    B -->|load<br/>upsert on city + timestamp| C[(DuckDB<br/>raw.hourly_observations)]
    C --> D[staging.hourly<br/>typed, de-duplicated]
    D --> E[mart.daily_weather<br/>complete days only]
    E --> F[mart.monthly_weather<br/>month-over-month delta]
    C --> G[Warehouse report<br/>coverage, gaps, extremes]
    E --> G
```

| Layer | What it holds | Why it exists |
| --- | --- | --- |
| `raw` | every hourly row, with `run_id` and `ingested_at` | replay and audit: you can see which run wrote what |
| `staging` | typed view, one row per city+timestamp | de-duplication happens once, in SQL, not in five places |
| `mart` | `daily_weather`, `monthly_weather` | what an analyst or a dashboard actually queries |

Orchestration is a Prefect flow with five tasks (extract, validate, load, transform,
report). Extract retries twice on failure; validation raises and stops the run before
anything is written if the payload is mostly unusable.

## Data source

**Open-Meteo** (`api.open-meteo.com` forecast endpoint and `archive-api.open-meteo.com` for
history): a free, keyless weather API, open data under CC-BY. No scraping, no login, no
rate-limit games - a real API with a real schema, which is what a pipeline should ingest.

Three Egyptian cities are configured (`cairo`, `alexandria`, `aswan`); everything below is
Cairo, because that is where the last run went.

## Results from the last runs

Backfill of 54 days, then a scheduled-style incremental run:

| Run | Mode | API calls | Rows extracted | Rows loaded | Warehouse rows after | New rows |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| `20261224T210622-b4a9bf` | backfill 2026-11-01 to 2026-12-24 | 1 | 1,296 | 1,296 | 1,296 | 1,296 |
| `20261224T210635-9b3222` | incremental, last 7 days | 1 | 192 | 192 | 1,296 | **0** |

The second run is the point: it re-pulled 192 hours that were already in the warehouse and
added zero rows. The load is an upsert keyed on `(city_id, observed_at)`, so a retried or
overlapping run is harmless - which is the property that lets you schedule a pipeline
without fear.

What the marts say about those 54 days:

| Month | Days | Avg temp | Min | Max | Precipitation | Humidity |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 2026-11 | 30 | 21.0 C | 13.0 C | 32.1 C | 2.5 mm | 58.6% |
| 2026-12 | 24 | 15.3 C | 7.2 C | 27.3 C | 2.7 mm | 56.1% |

December came in **5.7 C colder** than November (computed with a window function in
`sql/03_monthly.sql`). Extremes: hottest day 2026-11-02 (32.1 C), coldest night 2026-12-20
(7.2 C), wettest day 2026-12-02 (2.1 mm). **0 missing days** inside the range.

![Cairo temperature](reports/temperature_last_30_days.png)

Full output is committed: [`reports/warehouse_report.md`](reports/warehouse_report.md),
[`data/exports/daily_weather.csv`](data/exports/daily_weather.csv),
[`data/exports/monthly_weather.csv`](data/exports/monthly_weather.csv),
[`data/exports/ingest_runs.csv`](data/exports/ingest_runs.csv).

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -e .

# historical load (archive API)
python -m weather_pipeline run --city cairo --mode backfill --start 2026-11-01 --end 2026-12-24

# scheduled-style incremental pull (last 7 days + today), idempotent
python -m weather_pipeline run --city cairo --mode incremental --past-days 7

# no network: run the whole flow on a saved API response
python -m weather_pipeline run --source fixture --mode backfill

# export the marts to CSV
python scripts/export_marts.py
```

With Docker:

```bash
docker compose run --rm pipeline          # backfill, as configured in docker-compose.yml
docker build -t weather-pipeline . && docker run --rm weather-pipeline run --city alexandria
```

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q        # 20 tests
ruff check src tests
```

What is actually covered:

- **Extract**: parses the API shape, tolerates short columns, retries a `503` then succeeds,
  gives up after `max_retries`, fixture client returns the same rows.
- **Validate**: drops missing temperatures, duplicates, impossible values and bad timestamps
  with a warning each; errors on an empty payload; refuses a payload that is >50% unusable.
- **Load**: the upsert is idempotent, the watermark tracks the latest observation, run
  bookkeeping records status and counts.
- **Transform**: all three layers build, the daily mart keeps only 24-hour days, the monthly
  rollup produces one row per month.
- **Flow**: the whole Prefect flow runs end to end on fixtures, and a second identical run
  adds zero rows.

CI (`.github/workflows/ci.yml`) has three jobs: lint + tests on Python 3.10/3.11/3.12, an
offline run of the real flow (twice, to prove idempotency, with artifacts uploaded), and a
Docker build plus a run inside the container.

## Design decisions

- **DuckDB, not a cloud warehouse.** A single-file columnar warehouse with real SQL, no
  credentials, and it runs in CI in seconds. The SQL is the part that transfers; the engine
  is a deployment detail.
- **Upsert, not append.** `INSERT OR REPLACE` on a natural key means the pipeline can be
  re-run, retried, or overlapped without producing duplicates. Proven above with a 192-row
  re-pull that added nothing.
- **Validation is a gate, not a log line.** A payload that is mostly unusable raises and the
  run stops before writing. Bad rows that are individually unusable are dropped and counted
  in the report, so the number is visible rather than silent.
- **Complete days only in the mart.** `HAVING COUNT(*) = 24` keeps partial days out of
  aggregates, so a mid-day run cannot produce a fake cold day.
- **Tasks take primitives.** No live connections cross a task boundary, so each task can be
  retried independently and the flow stays replayable.

## Limitations

- Single-node DuckDB: no concurrency story beyond one writer. Fine for a daily batch, not
  for a team.
- The schedule itself is not in the repo - Prefect can run this on a cron via a deployment,
  but a deployment needs a Prefect server, so the repo ships the flow and the CLI and leaves
  the scheduler as a deployment decision.
- The archive endpoint lags the forecast endpoint by a few days, so backfills and
  incrementals are deliberately separate modes rather than one "just fetch everything" call.
- Prefect 3 occasionally prints a harmless `I/O operation on closed file` traceback while
  shutting down its temporary local server when stdout is redirected (pytest, CI). Results
  and exit codes are unaffected.
