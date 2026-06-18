#!/usr/bin/env python3
"""Quick inspect for papier.db. Usage:

    python scripts/inspect_db.py [path/to/papier.db]

Prints row counts and a few recent rows.
"""

import sqlite3
import sys
from pathlib import Path


def main() -> int:
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/papier.db")
    if not db.exists():
        print(f"no DB at {db}", file=sys.stderr)
        return 1
    conn = sqlite3.connect(str(db))
    conn.row_factory = sqlite3.Row

    def count(table: str) -> int:
        try:
            return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        except sqlite3.OperationalError:
            return -1

    print(f"DB: {db}")
    for t in ("sentiment", "checkpoint", "runs", "dropped_articles"):
        print(f"  {t:18s} {count(t)}")

    print("\n== Recent sentiment rows ==")
    rows = conn.execute(
        "SELECT symbol, window_start, sentiment, sentiment_confidence, materiality, geo_risk, "
        "article_count, source_count, status, truncated, score_source "
        "FROM sentiment ORDER BY window_start DESC LIMIT 10"
    ).fetchall()
    for r in rows:
        print(dict(r))

    print("\n== Recent runs ==")
    for r in conn.execute(
        "SELECT run_id, command, started_at, ended_at, rows_written, errors, notes "
        "FROM runs ORDER BY started_at DESC LIMIT 5"
    ).fetchall():
        print(dict(r))
    return 0


if __name__ == "__main__":
    sys.exit(main())
