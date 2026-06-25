import logging
from datetime import datetime
from pathlib import Path

from papier.config import Config
from papier.pipeline.window import group_by_symbol_window, window_end_iso
from papier.runs._common import (
    build_row,
    make_primary_source,
    make_score_source,
    make_scorer,
    prepare_window,
    score_window,
)
from papier.store.sqlite_store import SqliteStore
from papier.symbols import load_symbols
from papier.time_utils import iso, now_utc

log = logging.getLogger(__name__)


def run(
    cfg: Config,
    start: datetime,
    end: datetime,
    symbols_path: str | Path | None = None,
) -> None:
    symbols = load_symbols(symbols_path or cfg.paths.symbols_csv)
    if not symbols:
        print("No symbols loaded. Aborting.")
        return

    store = SqliteStore(cfg.paths.db)
    store.init()
    src = make_primary_source(cfg)
    scorer = make_scorer(cfg)
    score_source_str = make_score_source(cfg)
    universe = set(symbols)

    run_id = store.start_run("backfill")
    rows_written = 0
    errors = 0

    print(f"Backfill: {len(symbols)} symbols, {start.isoformat()} -> {end.isoformat()}")
    print(f"score_source = {score_source_str}")
    print(f"run_id = {run_id}")

    try:
        for s_idx, sym in enumerate(symbols, 1):
            cp = store.get_checkpoint(src.name, sym) or {}
            last_done = cp.get("last_scored_window_start")
            print(f"[{s_idx}/{len(symbols)}] {sym} (resume from {last_done or 'beginning'})")

            articles = list(src.fetch(sym, start, end))
            buckets = group_by_symbol_window(articles, universe=universe)
            sym_keys = sorted(k for k in buckets if k[0] == sym)

            for (this_sym, ws_iso) in sym_keys:
                if store.has_scored_row(sym, ws_iso, score_source_str):
                    continue
                arts = buckets[(this_sym, ws_iso)]
                plan, dropped_dups = prepare_window(arts, cfg)
                for d in dropped_dups:
                    store.log_dropped(src.name, d.source_id, sym, iso(d.published_at), "dup_title")
                for d in plan.dropped:
                    store.log_dropped(src.name, d.source_id, sym, iso(d.published_at), "over_cap")
                if not plan.chunks:
                    continue
                try:
                    scoring_fields, status = score_window(scorer, sym, plan, cfg)
                except Exception as e:
                    log.exception("scoring exception for %s %s: %s", sym, ws_iso, e)
                    errors += 1
                    continue
                row = build_row(
                    symbol=sym,
                    window_start_iso=ws_iso,
                    window_end_iso=window_end_iso(ws_iso),
                    plan=plan,
                    scoring_fields=scoring_fields,
                    status=status,
                    score_source_str=score_source_str,
                )
                if status != "ok":
                    errors += 1
                store.upsert_sentiment(row)
                store.replace_terms(sym, ws_iso, scoring_fields.get("terms") or [])
                store.set_checkpoint(
                    src.name, sym,
                    last_scored_window_start=ws_iso,
                    last_seen_published_at=row["published_at_max"],
                )
                rows_written += 1
            print(f"  {sym}: {rows_written} rows total so far, {errors} errors")
    finally:
        store.end_run(run_id, rows_written=rows_written, errors=errors, notes=None)
        store.close()
        print(f"\nDone. rows_written={rows_written} errors={errors}")
