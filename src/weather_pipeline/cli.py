"""CLI: python -m weather_pipeline run --city cairo --mode backfill"""

from __future__ import annotations

import argparse
import json
import logging
import sys

from .config import CITIES
from .flows import ingest_flow


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="weather_pipeline", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    run_parser = sub.add_parser("run", help="run the pipeline once")
    run_parser.add_argument("--city", default="cairo", choices=sorted(CITIES))
    run_parser.add_argument("--mode", default="incremental", choices=["incremental", "backfill"])
    run_parser.add_argument("--start", default=None, help="backfill start date (YYYY-MM-DD)")
    run_parser.add_argument("--end", default=None, help="backfill end date (YYYY-MM-DD)")
    run_parser.add_argument("--past-days", type=int, default=7, help="incremental window")
    run_parser.add_argument("--source", default="api", choices=["api", "fixture"])
    run_parser.add_argument("--fixtures-dir", default="tests/fixtures")
    run_parser.add_argument("--warehouse", default="")
    run_parser.add_argument("--reports-dir", default="")
    run_parser.add_argument("--json", action="store_true", help="print the summary as JSON")
    run_parser.set_defaults(func=run)
    return parser


def run(args) -> int:
    summary = ingest_flow(
        city_name=args.city,
        mode=args.mode,
        start=args.start,
        end=args.end,
        past_days=args.past_days,
        source=args.source,
        fixtures_dir=args.fixtures_dir,
        warehouse_path=args.warehouse,
        reports_dir=args.reports_dir,
    )
    if args.json:
        print(json.dumps(summary, indent=2))
    else:
        print()
        print(f"run          : {summary['run_id']} ({summary['mode']})")
        print(f"city         : {summary['city']}")
        print(f"api calls    : {summary['api_calls']} (retries: {summary['retries']})")
        print(f"rows         : extracted {summary['rows_extracted']}, "
              f"valid {summary['rows_valid']}, loaded {summary['rows_loaded']}")
        print(f"warehouse    : {summary['rows_before']} -> {summary['rows_after']} rows "
              f"(new: {summary['new_rows']})")
        print(f"watermark    : {summary['watermark_before']} -> {summary['watermark_after']}")
        print(f"models       : {', '.join(summary['models'])}")
        print(f"report       : {summary['report']}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s", stream=sys.stderr)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
