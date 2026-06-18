#!/usr/bin/env python3
"""Sanity-check the sentiment dataset after a backfill.

    uv run python scripts/validate.py [path/to/papier.db]

Reports volume, score distributions, event-flag fire rates, point-in-time
integrity, and a small spot-check sample. Read-only.
"""

import sqlite3
import statistics
import sys
from collections import Counter
from pathlib import Path

EVENT_FLAGS = (
    "contract_award", "guidance", "mna", "regulatory_export",
    "litigation", "analyst_action", "commodity_move",
)


def hr(t: str) -> None:
    print(f"\n=== {t} ===")


def percentiles(xs: list[float], ps=(5, 25, 50, 75, 95)) -> str:
    if not xs:
        return "n/a"
    xs = sorted(xs)
    out = []
    for p in ps:
        i = max(0, min(len(xs) - 1, round(p / 100 * (len(xs) - 1))))
        out.append(f"p{p}={xs[i]:+.3f}")
    return "  ".join(out)


def main() -> int:
    db = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("data/papier.db")
    if not db.exists():
        print(f"no DB at {db}", file=sys.stderr)
        return 1
    c = sqlite3.connect(str(db))
    c.row_factory = sqlite3.Row

    hr("Run history (most recent 5)")
    for r in c.execute(
        "SELECT run_id, command, started_at, ended_at, rows_written, errors, notes "
        "FROM runs ORDER BY started_at DESC LIMIT 5"
    ):
        print(" ", dict(r))

    hr("Volume")
    total = c.execute("SELECT COUNT(*) FROM sentiment").fetchone()[0]
    syms = c.execute("SELECT COUNT(DISTINCT symbol) FROM sentiment").fetchone()[0]
    dr = c.execute("SELECT MIN(window_start), MAX(window_start) FROM sentiment").fetchone()
    print(f"  sentiment rows:      {total}")
    print(f"  distinct symbols:    {syms}")
    print(f"  date range:          {dr[0]} -> {dr[1]}")

    hr("Rows per symbol (top 10 + bottom 10 of symbols-with-rows)")
    counts = c.execute(
        "SELECT symbol, COUNT(*) n FROM sentiment GROUP BY symbol ORDER BY n DESC"
    ).fetchall()
    nvals = [r["n"] for r in counts]
    if nvals:
        print(f"  min={min(nvals)}  p50={sorted(nvals)[len(nvals)//2]}  max={max(nvals)}  mean={statistics.mean(nvals):.1f}")
        print(f"  top 10:    {[(r['symbol'], r['n']) for r in counts[:10]]}")
        print(f"  bottom 10: {[(r['symbol'], r['n']) for r in counts[-10:]]}")

    hr("Status mix (must be mostly 'ok')")
    for r in c.execute("SELECT status, COUNT(*) n FROM sentiment GROUP BY status"):
        print(" ", dict(r))

    hr("Truncation rate (1 = per-window cap hit)")
    t = c.execute("SELECT SUM(truncated) AS t, COUNT(*) AS n FROM sentiment").fetchone()
    print(f"  truncated rows: {t['t'] or 0} / {t['n']}  ({(t['t'] or 0)/max(1,t['n'])*100:.2f}%)")

    hr("Dropped articles (by reason)")
    for r in c.execute("SELECT reason, COUNT(*) n FROM dropped_articles GROUP BY reason"):
        print(" ", dict(r))

    hr("Score distributions")
    rows = c.execute(
        "SELECT sentiment, sentiment_confidence, materiality, geo_risk, article_count, source_count "
        "FROM sentiment WHERE status='ok'"
    ).fetchall()
    if rows:
        sent = [r["sentiment"] for r in rows]
        conf = [r["sentiment_confidence"] for r in rows]
        mat = [r["materiality"] for r in rows]
        geo = [r["geo_risk"] for r in rows]
        ac = [r["article_count"] for r in rows]
        sc = [r["source_count"] for r in rows]
        print(f"  sentiment             {percentiles(sent)}")
        print(f"                        mean={statistics.mean(sent):+.3f}  stdev={statistics.pstdev(sent):.3f}  N={len(sent)}")
        zero_share = sum(1 for x in sent if abs(x) < 1e-6) / len(sent)
        print(f"                        exact zeros: {zero_share*100:.1f}%")
        print(f"  sentiment_confidence  {percentiles(conf, (5,25,50,75,95))}")
        print(f"  materiality           {percentiles(mat, (5,25,50,75,95))}  high(>=0.7): {sum(1 for x in mat if x>=0.7)}")
        print(f"  geo_risk              {percentiles(geo, (5,25,50,75,95))}  high(>=0.7): {sum(1 for x in geo if x>=0.7)}")
        print(f"  article_count         min={min(ac)} p50={sorted(ac)[len(ac)//2]} max={max(ac)} mean={statistics.mean(ac):.1f}")
        print(f"  source_count          min={min(sc)} p50={sorted(sc)[len(sc)//2]} max={max(sc)} mean={statistics.mean(sc):.1f}")

    hr("Event flag fire rates (% of ok rows)")
    n_ok = c.execute("SELECT COUNT(*) FROM sentiment WHERE status='ok'").fetchone()[0]
    for f in EVENT_FLAGS:
        n = c.execute(f"SELECT SUM({f}) FROM sentiment WHERE status='ok'").fetchone()[0] or 0
        print(f"  {f:20s} {n:5d}  ({n/max(1,n_ok)*100:.2f}%)")

    hr("Point-in-time integrity (must all be 0)")
    bad1 = c.execute(
        "SELECT COUNT(*) FROM sentiment WHERE published_at_max > window_end"
    ).fetchone()[0]
    bad2 = c.execute(
        "SELECT COUNT(*) FROM sentiment WHERE window_start >= window_end"
    ).fetchone()[0]
    bad3 = c.execute(
        "SELECT COUNT(*) FROM sentiment WHERE scored_at < window_end"
    ).fetchone()[0]
    print(f"  published_at_max > window_end:   {bad1}")
    print(f"  window_start  >= window_end:     {bad2}")
    print(f"  scored_at     <  window_end:     {bad3}  (informational; not a bug)")

    hr("Score-source consistency")
    sources = c.execute("SELECT score_source, COUNT(*) n FROM sentiment GROUP BY score_source").fetchall()
    for r in sources:
        print(" ", dict(r))
    if len(sources) > 1:
        print("  WARNING: multiple score_sources in DB. Mixing model versions silently corrupts a backtest.")

    hr("Spot check: 5 highest-materiality rows")
    for r in c.execute(
        "SELECT symbol, window_start, sentiment, materiality, geo_risk, article_count, "
        + ", ".join(EVENT_FLAGS) +
        " FROM sentiment WHERE status='ok' ORDER BY materiality DESC, ABS(sentiment) DESC LIMIT 5"
    ):
        print(" ", dict(r))

    hr("Spot check: 5 highest |sentiment| rows")
    for r in c.execute(
        "SELECT symbol, window_start, sentiment, materiality, sentiment_confidence, article_count "
        "FROM sentiment WHERE status='ok' ORDER BY ABS(sentiment) DESC LIMIT 5"
    ):
        print(" ", dict(r))

    hr("Spot check: any non-zero geo_risk rows")
    n_geo = c.execute(
        "SELECT COUNT(*) FROM sentiment WHERE status='ok' AND geo_risk > 0"
    ).fetchone()[0]
    print(f"  rows with geo_risk > 0: {n_geo}")
    for r in c.execute(
        "SELECT symbol, window_start, sentiment, materiality, geo_risk, regulatory_export "
        "FROM sentiment WHERE status='ok' AND geo_risk > 0 "
        "ORDER BY geo_risk DESC, materiality DESC LIMIT 5"
    ):
        print(" ", dict(r))

    hr("Universe coverage")
    cp = c.execute("SELECT COUNT(DISTINCT symbol) FROM checkpoint").fetchone()[0]
    sent_syms = c.execute("SELECT COUNT(DISTINCT symbol) FROM sentiment").fetchone()[0]
    print(f"  symbols with checkpoint:    {cp}")
    print(f"  symbols with sentiment row: {sent_syms}")
    print(f"  -> {cp - sent_syms} symbols had Alpaca news fetched but zero scored windows (no news, or all dropped)")

    # ---- terms section ----
    n_terms_total = c.execute("SELECT COUNT(*) FROM term").fetchone()[0]
    if n_terms_total == 0:
        hr("Terms")
        print("  no term rows — older score_source produced this dataset, skipping.")
        return 0

    hr("Term volume")
    n_rows_ok = c.execute("SELECT COUNT(*) FROM sentiment WHERE status='ok'").fetchone()[0]
    n_rows_with_terms = c.execute(
        "SELECT COUNT(DISTINCT symbol || '|' || window_start) FROM term"
    ).fetchone()[0]
    distinct_terms = c.execute("SELECT COUNT(DISTINCT term) FROM term").fetchone()[0]
    print(f"  total term rows:                  {n_terms_total}")
    print(f"  windows with at least one term:   {n_rows_with_terms} / {n_rows_ok}  ({n_rows_with_terms/max(1,n_rows_ok)*100:.1f}%)")
    print(f"  distinct term vocabulary size:    {distinct_terms}")
    print(f"  mean terms per window-with-terms: {n_terms_total / max(1,n_rows_with_terms):.2f}")
    print(f"  mean terms per ok row (incl 0s):  {n_terms_total / max(1,n_rows_ok):.2f}")

    hr("Terms per window distribution")
    counts_per_window = [r[0] for r in c.execute(
        "SELECT COUNT(*) FROM term GROUP BY symbol, window_start"
    ).fetchall()]
    if counts_per_window:
        cs = sorted(counts_per_window)
        def pct(p): return cs[max(0, min(len(cs)-1, round(p/100*(len(cs)-1))))]
        print(f"  min={min(cs)}  p25={pct(25)}  p50={pct(50)}  p75={pct(75)}  p95={pct(95)}  max={max(cs)}")

    hr("Top 20 most frequent terms (by window count)")
    rows = c.execute(
        "SELECT term, COUNT(*) n, ROUND(AVG(weight),3) mean_weight, ROUND(AVG(term_sentiment),3) mean_sent "
        "FROM term GROUP BY term ORDER BY n DESC LIMIT 20"
    ).fetchall()
    for r in rows:
        print(f"  {r['term']:30s} n={r['n']:4d}  mean_w={r['mean_weight']:.2f}  mean_sent={r['mean_sent']:+.2f}")

    hr("Top 20 'most influential' terms (window_count x mean_weight)")
    rows = c.execute(
        "SELECT term, COUNT(*) n, ROUND(AVG(weight),3) mean_weight, "
        "ROUND(AVG(term_sentiment),3) mean_sent, "
        "ROUND(COUNT(*) * AVG(weight), 2) influence "
        "FROM term GROUP BY term ORDER BY influence DESC LIMIT 20"
    ).fetchall()
    for r in rows:
        print(f"  {r['term']:30s} n={r['n']:4d}  mean_w={r['mean_weight']:.2f}  mean_sent={r['mean_sent']:+.2f}  influence={r['influence']:.2f}")

    hr("Canonical-form audit")
    import re
    bad_kebab = re.compile(r"[^a-z0-9\-]")
    bad = c.execute("SELECT DISTINCT term FROM term").fetchall()
    non_kebab = [r["term"] for r in bad if bad_kebab.search(r["term"]) or r["term"].startswith("-") or r["term"].endswith("-")]
    if non_kebab:
        print(f"  WARN: {len(non_kebab)} terms violate kebab-case: {non_kebab[:10]}{'...' if len(non_kebab)>10 else ''}")
    else:
        print("  all terms pass kebab-case ✔")
    too_long = c.execute("SELECT COUNT(DISTINCT term) FROM term WHERE LENGTH(term) > 30").fetchone()[0]
    too_short = c.execute("SELECT COUNT(DISTINCT term) FROM term WHERE LENGTH(term) < 3").fetchone()[0]
    print(f"  terms longer than 30 chars: {too_long}")
    print(f"  terms shorter than 3 chars: {too_short}")

    hr("Term sentiment distribution")
    ts = [r["term_sentiment"] for r in c.execute("SELECT term_sentiment FROM term").fetchall()]
    if ts:
        ts_sorted = sorted(ts)
        def pct(p): return ts_sorted[max(0, min(len(ts_sorted)-1, round(p/100*(len(ts_sorted)-1))))]
        print(f"  p5={pct(5):+.2f}  p25={pct(25):+.2f}  p50={pct(50):+.2f}  p75={pct(75):+.2f}  p95={pct(95):+.2f}")
        neg = sum(1 for x in ts if x < -0.2)
        pos = sum(1 for x in ts if x > 0.2)
        neutral = sum(1 for x in ts if -0.2 <= x <= 0.2)
        print(f"  neg(<-0.2): {neg}  neutral(±0.2): {neutral}  pos(>+0.2): {pos}")

    hr("Term persistence (sticky terms — same term, same symbol, multiple windows)")
    sticky = c.execute(
        "SELECT symbol, term, COUNT(*) windows_seen "
        "FROM term GROUP BY symbol, term HAVING windows_seen > 1 "
        "ORDER BY windows_seen DESC LIMIT 15"
    ).fetchall()
    if sticky:
        print(f"  top 15 (symbol, term, windows where it appeared):")
        for r in sticky:
            print(f"    {r['symbol']:8s} {r['term']:30s} {r['windows_seen']}")
        n_sticky = c.execute(
            "SELECT COUNT(*) FROM (SELECT symbol, term FROM term GROUP BY symbol, term HAVING COUNT(*) > 1)"
        ).fetchone()[0]
        print(f"  total (symbol, term) pairs with >1 window: {n_sticky}")
    else:
        print("  no terms appeared in more than one window for any symbol — persistence is weak in 1-month sample")

    hr("Score-source check (terms run should be a single source)")
    for r in c.execute("SELECT score_source, COUNT(*) n FROM sentiment GROUP BY score_source"):
        print(" ", dict(r))

    return 0


if __name__ == "__main__":
    sys.exit(main())
