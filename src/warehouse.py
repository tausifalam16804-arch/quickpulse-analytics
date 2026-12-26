"""SQLite warehouse loader for QuickPulse Analytics."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Dict

import pandas as pd

from src.config import DB_PATH, SAMPLE_DIR, SQL_DIR, ensure_directories

logger = logging.getLogger(__name__)

TABLE_LOAD_ORDER = [
    "dim_cities",
    "dim_dark_stores",
    "dim_products",
    "dim_customers",
    "dim_riders",
    "fact_orders",
    "fact_order_items",
    "fact_deliveries",
    "fact_inventory_snapshots",
    "fact_experiment_assignments",
]


def build_warehouse(tables: Dict[str, pd.DataFrame], db_path: Path = DB_PATH) -> Path:
    """Create schema, load all tables with FK integrity, and build KPI views."""
    ensure_directories()
    if db_path.exists():
        db_path.unlink()

    schema_sql = (SQL_DIR / "01_schema.sql").read_text(encoding="utf-8")
    views_sql = (SQL_DIR / "02_kpi_views.sql").read_text(encoding="utf-8")

    conn = sqlite3.connect(db_path)
    try:
        conn.execute("PRAGMA foreign_keys = ON;")
        conn.executescript(schema_sql)
        for name in TABLE_LOAD_ORDER:
            df = tables[name]
            df.to_sql(name, conn, if_exists="append", index=False, chunksize=5000)
            logger.info("Loaded %-28s %7d rows", name, len(df))
        conn.executescript(views_sql)
        conn.commit()
    finally:
        conn.close()

    # Export tiny 40-row previews for GitHub browsing
    for name in TABLE_LOAD_ORDER:
        tables[name].head(40).to_csv(SAMPLE_DIR / f"{name}_sample.csv", index=False)

    logger.info("SQLite warehouse ready at %s (%.2f MB)", db_path, db_path.stat().st_size / 1e6)
    return db_path
