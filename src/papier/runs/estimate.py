import logging
import random
import time
from datetime import datetime, timezone
from pathlib import Path

from papier.config import Config
from papier.pipeline.window import group_by_symbol_window, window_end_iso
from papier.runs._common import make_primary_source, make_scorer, prepare_window, score_window
from papier.symbols import load_symbols

log = logging.getLogger(__name__)


def run(
    cfg: Config,
    start: datetime,
    end: datetime,
    symbol_sample: int | None = None,
    symbols_path: str | Path | None = None,
) -> None:
    symbols = load_symbols(symbols_path or cfg.paths.symbols_csv)
    if symbol_sample is not None and symbol_sample < len(symbols):
        rng = random.Random(0)
        symbols_run = rng.sample(symbols, symbol_sample)
        scale_factor = len(symbols) / symbol_sample
    else:
        symbols_run = symbols
        scale_factor = 1.0

    src = make_primary_source(cfg)
    universe = set(symbols)

    print(f"Estimating against {len(symbols_run)} symbols (full universe: {len(symbols)})")
    print(f"Range: {start.isoformat()} -> {end.isoformat()}")
    if scale_factor != 1.0:
        print(f"Sampling {len(symbols_run)}/{len(symbols)} symbols; will scale counts by {scale_factor:.2f}x")

    all_articles_count = 0
    window_articles: dict[tuple[str, str], list] = {}

    for i, sym in enumerate(symbols_run, 1):
        articles = list(src.fetch(sym, start, end))
        all_articles_count += len(articles)
        sym_windows = group_by_symbol_window(articles, universe=universe)
        for k, v in sym_windows.items():
            window_articles[k] = v
        if i % 5 == 0 or i == len(symbols_run):
            print(f"  scanned {i}/{len(symbols_run)} symbols, "
                  f"{all_articles_count} articles, {len(window_articles)} populated windows")

    sampled_count_articles = all_articles_count
    sampled_count_windows = len(window_articles)
    proj_articles = int(sampled_count_articles * scale_factor)
    proj_windows = int(sampled_count_windows * scale_factor)

    print()
    print("== Counts ==")
    print(f"  articles (sampled):        {sampled_count_articles}")
    print(f"  populated windows (sampled): {sampled_count_windows}")
    print(f"  projected articles (full universe): {proj_articles}")
    print(f"  projected populated windows (full universe): {proj_windows}")

    if not window_articles:
        print("\nNo populated windows in sample; cannot time Ollama. Exiting.")
        return

    scorer = make_scorer(cfg)
    keys = list(window_articles.keys())
    rng = random.Random(0)
    rng.shuffle(keys)
    n_sample = min(cfg.estimate.sample_windows, len(keys))
    timing_keys = keys[:n_sample]
    warmup = cfg.estimate.warmup_windows

    print(f"\n== Ollama timing sample ({n_sample} windows, dropping first {warmup} for warmup) ==")
    elapsed_per_window: list[float] = []
    for idx, k in enumerate(timing_keys, 1):
        (sym, ws_iso) = k
        plan, _ = prepare_window(window_articles[k], cfg)
        if not plan.chunks:
            continue
        t0 = time.monotonic()
        _ = score_window(scorer, sym, plan, cfg)
        dt = time.monotonic() - t0
        if idx > warmup:
            elapsed_per_window.append(dt)
        print(f"  [{idx}/{n_sample}] {sym} {ws_iso}  chunks={len(plan.chunks)}  {dt:.2f}s")

    if not elapsed_per_window:
        print("\nNo timing samples after warmup; increase sample_windows in config.")
        return

    mean_s = sum(elapsed_per_window) / len(elapsed_per_window)
    projected_total_s = mean_s * proj_windows

    print()
    print("== Projection ==")
    print(f"  mean per-window latency: {mean_s:.2f}s")
    print(f"  projected backfill wall-clock: {_fmt_duration(projected_total_s)}")
    print(f"  (= {mean_s:.2f}s/window * {proj_windows} windows)")


def _fmt_duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    minutes = seconds / 60
    if minutes < 60:
        return f"{minutes:.1f} min"
    hours = minutes / 60
    if hours < 48:
        return f"{hours:.1f} h"
    days = hours / 24
    return f"{days:.1f} days"
