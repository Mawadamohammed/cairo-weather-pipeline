"""Transform: run the SQL models in order against the warehouse."""

from __future__ import annotations

from pathlib import Path

from .load import Warehouse

SQL_DIR = Path(__file__).resolve().parents[2] / "sql"


def run_models(warehouse: Warehouse, sql_dir: str | Path | None = None) -> list[str]:
    directory = Path(sql_dir) if sql_dir else SQL_DIR
    executed: list[str] = []
    for path in sorted(directory.glob("*.sql")):
        warehouse.conn.execute(path.read_text(encoding="utf-8"))
        executed.append(path.name)
    return executed
