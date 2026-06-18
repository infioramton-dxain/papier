"""Shared helpers for run subcommands."""

import logging

from papier.config import Config, score_source_id
from papier.pipeline.cap import WindowPlan, cap_and_chunk
from papier.pipeline.dedupe import dedupe_articles
from papier.scoring.base import EVENT_FLAGS, ChunkScore, Scorer
from papier.scoring.confidence import derive_confidence
from papier.scoring.merge import merge_chunks
from papier.sources.base import Article, NewsSource
from papier.time_utils import iso, now_utc

log = logging.getLogger(__name__)


def make_scorer(cfg: Config) -> Scorer:
    if cfg.scorer.backend == "ollama":
        from papier.scoring.ollama_scorer import OllamaScorer
        return OllamaScorer(cfg.scorer)
    raise ValueError(f"unknown scorer backend: {cfg.scorer.backend}")


def make_primary_source(cfg: Config) -> NewsSource:
    if "alpaca" not in cfg.sources.active:
        raise RuntimeError("no active source: enable 'alpaca' in config.sources.active")
    if not (cfg.secrets.alpaca_api_key and cfg.secrets.alpaca_api_secret):
        raise RuntimeError(
            "Alpaca is active but ALPACA_API_KEY/ALPACA_API_SECRET are missing in .env"
        )
    from papier.sources.alpaca import AlpacaNewsSource
    return AlpacaNewsSource(
        api_key=cfg.secrets.alpaca_api_key,
        api_secret=cfg.secrets.alpaca_api_secret,
        rate_limit_per_min=cfg.sources.alpaca_rate_limit_per_min,
    )


def score_window(
    scorer: Scorer,
    symbol: str,
    plan: WindowPlan,
    cfg: Config,
) -> tuple[dict, str]:
    """Score a window's chunks and return a partial row payload + status.

    Caller wraps with window_start/window_end/published_at_max/etc.
    Returns (scoring_fields_dict, status). status is 'ok' or 'malformed_json'.
    """
    chunk_scores: list[ChunkScore] = []
    failed = False
    for chunk in plan.chunks:
        cs = scorer.score_chunk(symbol, chunk)
        if cs is None:
            failed = True
            break
        chunk_scores.append(cs)

    if failed or not chunk_scores:
        nulls = {
            "sentiment": None,
            "sentiment_confidence": None,
            "materiality": None,
            "geo_risk": None,
            **{f: 0 for f in EVENT_FLAGS},
            "terms": [],
        }
        return nulls, "malformed_json"

    merged = merge_chunks(
        chunk_scores,
        term_cap=cfg.terms.cap,
        term_min_weight=cfg.terms.min_weight,
    )
    confidence = derive_confidence(
        article_count=plan.kept_count,
        source_count=plan.source_count,
        chunk_sentiments=[cs.sentiment for cs in chunk_scores],
        cfg=cfg.confidence,
    )
    return (
        {
            "sentiment": merged.sentiment,
            "sentiment_confidence": confidence,
            "materiality": merged.materiality,
            "geo_risk": merged.geo_risk,
            **merged.flags,
            "terms": [
                {"term": t.term, "weight": t.weight, "term_sentiment": t.term_sentiment}
                for t in merged.terms
            ],
        },
        "ok",
    )


def prepare_window(articles: list[Article], cfg: Config) -> tuple[WindowPlan, list[Article]]:
    """Dedupe + cap + chunk. Returns (plan, dropped_dups)."""
    kept, dropped = dedupe_articles(articles)
    plan = cap_and_chunk(
        kept,
        chunk_size_max=cfg.windowing.chunk_size_max,
        chunks_per_window_max=cfg.windowing.chunks_per_window_max,
    )
    return plan, dropped


def build_row(
    symbol: str,
    window_start_iso: str,
    window_end_iso: str,
    plan: WindowPlan,
    scoring_fields: dict,
    status: str,
    score_source_str: str,
) -> dict:
    published_at_max = max((a.published_at for c in plan.chunks for a in c), default=None)
    if published_at_max is None:
        raise ValueError(f"window has no articles after cap: {symbol} {window_start_iso}")
    # terms come out via scoring_fields but are not a sentiment-table column;
    # caller writes them via SqliteStore.replace_terms() separately.
    sentiment_fields = {k: v for k, v in scoring_fields.items() if k != "terms"}
    row = {
        "symbol": symbol,
        "window_start": window_start_iso,
        "window_end": window_end_iso,
        "published_at_max": iso(published_at_max),
        "scored_at": iso(now_utc()),
        "score_source": score_source_str,
        "article_count": plan.kept_count,
        "source_count": plan.source_count,
        "truncated": 1 if plan.truncated else 0,
        "status": status,
        **sentiment_fields,
    }
    return row


def make_score_source(cfg: Config) -> str:
    from papier.scoring.prompts import PROMPT_VERSION
    return f"{score_source_id(cfg.scorer)}:{PROMPT_VERSION}"
