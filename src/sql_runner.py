"""Execute named SQL business queries from sql/03_business_queries.sql."""

from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Dict

import pandas as pd

from src.config import DB_PATH, SQL_DIR

QUERY_MARKER_RE = re.compile(r"^--\s*@query:\s*([a-zA-Z0-9_]+)\s*$")


def load_named_queries(sql_file: Path = SQL_DIR / "03_business_queries.sql") -> Dict[str, str]:
    """Parse `-- @query: name` blocks into a dict of SQL strings."""
    queries: Dict[str, str] = {}
    current_name: str | None = None
    buffer: list[str] = []

    for line in sql_file.read_text(encoding="utf-8").splitlines():
        match = QUERY_MARKER_RE.match(line.strip())
        if match:
            if current_name and buffer:
                queries[current_name] = "\n".join(buffer).strip()
            current_name = match.group(1)
            buffer = []
        elif current_name is not None:
            buffer.append(line)

    if current_name and buffer:
        queries[current_name] = "\n".join(buffer).strip()

    return queries


def run_all_business_queries(db_path: Path = DB_PATH) -> Dict[str, pd.DataFrame]:
    """Run every named query in sql/03_business_queries.sql against SQLite."""
    queries = load_named_queries()
    results: Dict[str, pd.DataFrame] = {}
    conn = sqlite3.connect(db_path)
    try:
        for name, sql in queries.items():
            results[name] = pd.read_sql_query(sql, conn)
    finally:
        conn.close()
    return results
