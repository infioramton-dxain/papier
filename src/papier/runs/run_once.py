import logging
from datetime import datetime, timedelta, timezone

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
from papier.time_utils import hour_floor, iso, now_utc, parse_iso

log = logging.getLogger(__name__)


def run(cfg: Config) -> None:
    symbols = load_symbols(cfg.paths.symbols_csv)
    if not symbols:
        print("No symbols loaded. Aborting.")
        return

    store = SqliteStore(cfg.paths.db)
    store.init()
    src = make_primary_source(cfg)
    scorer = make_scorer(cfg)
    score_source_str = make_score_source(cfg)
    universe = set(symbols)
    now = now_utc()
    cutoff = hour_floor(now)  # exclusive upper bound: only score closed windows (window_end <= cutoff)

    run_id = store.start_run("run-once")
    rows_written = 0
    errors = 0
    late_dropped = 0

    print(f"run-once at {iso(now)}; closed-window cutoff = {iso(cutoff)}")

    try:
        for sym in symbols:
            cp = store.get_checkpoint(src.name, sym) or {}
            last_seen_iso = cp.get("last_seen_published_at")
            last_done = cp.get("last_scored_window_start")
            start = parse_iso(last_seen_iso) if last_seen_iso else now - timedelta(hours=24)
            if start >= now:
                continue

            articles = list(src.fetch(sym, start, now))
            buckets = group_by_symbol_window(articles, universe=universe)
            sym_keys = sorted(k for k in buckets if k[0] == sym)

            latest_published = None
            for (this_sym, ws_iso) in sym_keys:
                ws_dt = parse_iso(ws_iso)
                if ws_dt >= cutoff:
                    # window not closed yet
                    continue
                arts = buckets[(this_sym, ws_iso)]
                latest_published = max(
                    a.published_at for a in arts
                ) if latest_published is None else max(latest_published, max(a.published_at for a in arts))

                if last_done and ws_iso <= last_done:
                    # already-scored window receiving late articles. Log + skip.
                    for a in arts:
                        store.log_dropped(src.name, a.source_id, sym, iso(a.published_at), "late")
                        late_dropped += 1
                    continue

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

            if latest_published is not None:
                store.set_checkpoint(
                    src.name, sym,
                    last_scored_window_start=None,
                    last_seen_published_at=iso(latest_published),
                )
    finally:
        store.end_run(
            run_id,
            rows_written=rows_written,
            errors=errors,
            notes=f"late_dropped={late_dropped}",
        )
        store.close()
        print(f"Done. rows_written={rows_written} errors={errors} late_dropped={late_dropped}")
