from papier.store.sqlite_store import SqliteStore


def _make_store(tmp_path):
    db = tmp_path / "papier.db"
    s = SqliteStore(db)
    s.init()
    return s


def _row(symbol: str, window_start: str, **overrides) -> dict:
    base = {
        "symbol": symbol,
        "window_start": window_start,
        "window_end": "2026-06-18T15:00:00Z",
        "published_at_max": "2026-06-18T14:55:00Z",
        "scored_at": "2026-06-18T14:59:00Z",
        "score_source": "ollama:llama3.1:8b-instruct-q4_K_M",
        "article_count": 3,
        "source_count": 2,
        "truncated": 0,
        "status": "ok",
        "sentiment": 0.5,
        "sentiment_confidence": 0.7,
        "materiality": 0.3,
        "geo_risk": 0.0,
        "contract_award": 0, "guidance": 0, "mna": 0, "regulatory_export": 0,
        "litigation": 0, "analyst_action": 0, "commodity_move": 0,
    }
    base.update(overrides)
    return base


def test_init_is_idempotent(tmp_path):
    s = _make_store(tmp_path)
    s.init()  # second init must not raise
    s.close()


def test_upsert_overwrites_on_pk(tmp_path):
    s = _make_store(tmp_path)
    s.upsert_sentiment(_row("AAPL", "2026-06-18T14:00:00Z", sentiment=0.5))
    s.upsert_sentiment(_row("AAPL", "2026-06-18T14:00:00Z", sentiment=-0.3))
    rows = s._conn.execute("SELECT sentiment FROM sentiment").fetchall()
    assert len(rows) == 1
    assert rows[0]["sentiment"] == -0.3
    s.close()


def test_has_scored_row_matches_on_source(tmp_path):
    s = _make_store(tmp_path)
    src_a = "ollama:llama3.1:8b-instruct-q4_K_M:p2-terms"
    src_b = "ollama:llama3.1:8b-instruct-q4_K_M:p3-terms"
    ws = "2026-06-18T14:00:00Z"
    assert s.has_scored_row("AAPL", ws, src_a) is False
    s.upsert_sentiment(_row("AAPL", ws, score_source=src_a))
    assert s.has_scored_row("AAPL", ws, src_a) is True
    # different source must not match — re-score on model/prompt change still happens
    assert s.has_scored_row("AAPL", ws, src_b) is False
    # different symbol or window must not match
    assert s.has_scored_row("MSFT", ws, src_a) is False
    assert s.has_scored_row("AAPL", "2026-06-18T15:00:00Z", src_a) is False
    s.close()


def test_checkpoint_roundtrip(tmp_path):
    s = _make_store(tmp_path)
    assert s.get_checkpoint("alpaca", "AAPL") is None
    s.set_checkpoint("alpaca", "AAPL",
                     last_scored_window_start="2026-06-18T14:00:00Z",
                     last_seen_published_at="2026-06-18T14:55:00Z")
    cp = s.get_checkpoint("alpaca", "AAPL")
    assert cp["last_scored_window_start"] == "2026-06-18T14:00:00Z"
    # partial update keeps the other column
    s.set_checkpoint("alpaca", "AAPL",
                     last_scored_window_start=None,
                     last_seen_published_at="2026-06-18T16:00:00Z")
    cp = s.get_checkpoint("alpaca", "AAPL")
    assert cp["last_scored_window_start"] == "2026-06-18T14:00:00Z"
    assert cp["last_seen_published_at"] == "2026-06-18T16:00:00Z"
    s.close()


def test_runs_lifecycle(tmp_path):
    s = _make_store(tmp_path)
    rid = s.start_run("backfill")
    s.end_run(rid, rows_written=42, errors=1, notes="hello")
    row = s._conn.execute("SELECT * FROM runs WHERE run_id=?", (rid,)).fetchone()
    assert row["rows_written"] == 42
    assert row["errors"] == 1
    assert row["notes"] == "hello"
    assert row["ended_at"] is not None
    s.close()


def test_dropped_articles_log(tmp_path):
    s = _make_store(tmp_path)
    s.log_dropped("alpaca", "id1", "AAPL", "2026-06-18T14:30:00Z", "dup_title")
    s.log_dropped("alpaca", "id1", "AAPL", "2026-06-18T14:30:00Z", "dup_title")  # OR IGNORE
    rows = s._conn.execute("SELECT COUNT(*) AS n FROM dropped_articles").fetchone()
    assert rows["n"] == 1
    s.close()
