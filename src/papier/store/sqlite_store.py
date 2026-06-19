import sqlite3
import uuid
from importlib import resources
from pathlib import Path

from papier.scoring.base import EVENT_FLAGS
from papier.time_utils import iso, now_utc


SENTIMENT_COLUMNS = (
    "symbol",
    "window_start",
    "window_end",
    "published_at_max",
    "scored_at",
    "score_source",
    "article_count",
    "source_count",
    "truncated",
    "status",
    "sentiment",
    "sentiment_confidence",
    "materiality",
    "geo_risk",
    *EVENT_FLAGS,
)


def _schema_sql() -> str:
    return resources.files("papier.store").joinpath("schema.sql").read_text()


class SqliteStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")

    def init(self) -> None:
        self._conn.executescript(_schema_sql())

    def close(self) -> None:
        self._conn.close()

    def upsert_sentiment(self, row: dict) -> None:
        cols = SENTIMENT_COLUMNS
        placeholders = ",".join(f":{c}" for c in cols)
        col_list = ",".join(cols)
        update_assignments = ",".join(f"{c}=excluded.{c}" for c in cols if c not in ("symbol", "window_start"))
        sql = (
            f"INSERT INTO sentiment ({col_list}) VALUES ({placeholders}) "
            f"ON CONFLICT(symbol, window_start) DO UPDATE SET {update_assignments}"
        )
        params = {c: row.get(c) for c in cols}
        self._conn.execute(sql, params)

    def has_scored_row(self, symbol: str, window_start: str, score_source: str) -> bool:
        cur = self._conn.execute(
            "SELECT 1 FROM sentiment WHERE symbol=? AND window_start=? AND score_source=? LIMIT 1",
            (symbol, window_start, score_source),
        )
        return cur.fetchone() is not None

    def replace_terms(self, symbol: str, window_start: str, terms: list[dict]) -> None:
        """Replace all terms for a (symbol, window_start). Safe to call on
        re-score: drops any prior terms for the window, then inserts the new set.
        """
        self._conn.execute(
            "DELETE FROM term WHERE symbol=? AND window_start=?",
            (symbol, window_start),
        )
        if not terms:
            return
        self._conn.executemany(
            "INSERT INTO term (symbol, window_start, term, weight, term_sentiment) "
            "VALUES (:symbol, :window_start, :term, :weight, :term_sentiment)",
            [{"symbol": symbol, "window_start": window_start, **t} for t in terms],
        )

    def get_checkpoint(self, source: str, symbol: str) -> dict | None:
        cur = self._conn.execute(
            "SELECT * FROM checkpoint WHERE source=? AND symbol=?",
            (source, symbol),
        )
        r = cur.fetchone()
        return dict(r) if r else None

    def set_checkpoint(
        self,
        source: str,
        symbol: str,
        last_scored_window_start: str | None,
        last_seen_published_at: str | None,
    ) -> None:
        self._conn.execute(
            "INSERT INTO checkpoint (source, symbol, last_scored_window_start, last_seen_published_at) "
            "VALUES (?, ?, ?, ?) "
            "ON CONFLICT(source, symbol) DO UPDATE SET "
            "  last_scored_window_start = COALESCE(excluded.last_scored_window_start, checkpoint.last_scored_window_start),"
            "  last_seen_published_at   = COALESCE(excluded.last_seen_published_at,   checkpoint.last_seen_published_at)",
            (source, symbol, last_scored_window_start, last_seen_published_at),
        )

    def start_run(self, command: str) -> str:
        run_id = f"{now_utc().strftime('%Y%m%dT%H%M%SZ')}-{uuid.uuid4().hex[:8]}"
        self._conn.execute(
            "INSERT INTO runs (run_id, command, started_at) VALUES (?, ?, ?)",
            (run_id, command, iso(now_utc())),
        )
        return run_id

    def end_run(self, run_id: str, rows_written: int, errors: int, notes: str | None) -> None:
        self._conn.execute(
            "UPDATE runs SET ended_at=?, rows_written=?, errors=?, notes=? WHERE run_id=?",
            (iso(now_utc()), rows_written, errors, notes, run_id),
        )

    def log_dropped(
        self,
        source: str,
        source_id: str,
        symbol: str,
        published_at: str,
        reason: str,
    ) -> None:
        self._conn.execute(
            "INSERT OR IGNORE INTO dropped_articles "
            "(source, source_id, symbol, published_at, reason, seen_at) VALUES (?, ?, ?, ?, ?, ?)",
            (source, source_id, symbol, published_at, reason, iso(now_utc())),
        )
