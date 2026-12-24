"""Incremental weather pipeline: API -> validation -> DuckDB -> SQL marts."""

import os

# Prefect's own telemetry adds noise (and a second writer on its local SQLite)
# to a pipeline that has nothing to do with it. Off by default, overridable.
os.environ.setdefault("PREFECT_SERVER_ANALYTICS_ENABLED", "false")

__version__ = "1.0.0"
