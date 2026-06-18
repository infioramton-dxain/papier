from collections import defaultdict
from datetime import timedelta
from typing import Iterable

from papier.sources.base import Article
from papier.time_utils import hour_floor


def window_key(article: Article) -> tuple[str, str]:
    """For each (symbol_in_article, hour_floor(published_at)) the article belongs there.

    A multi-symbol article belongs to one window per tagged symbol.
    Returned key is (symbol, window_start_iso).
    """
    raise NotImplementedError  # unused; here for type doc; see group_by_symbol_window


def group_by_symbol_window(
    articles: Iterable[Article],
    universe: set[str] | None = None,
) -> dict[tuple[str, str], list[Article]]:
    """Group articles into fixed UTC clock-hour windows, per symbol.

    Multi-symbol articles are counted once per tagged symbol. If a universe is
    provided, only symbols in that set are kept; otherwise all tags are kept.
    Returns: { (symbol, iso_window_start) -> [articles sorted by published_at] }
    """
    buckets: dict[tuple[str, str], list[Article]] = defaultdict(list)
    for a in articles:
        ws = hour_floor(a.published_at)
        ws_iso = ws.strftime("%Y-%m-%dT%H:%M:%SZ")
        for sym in a.symbols:
            if universe is not None and sym not in universe:
                continue
            buckets[(sym, ws_iso)].append(a)
    for k in buckets:
        buckets[k].sort(key=lambda a: a.published_at)
    return dict(buckets)


def window_end_iso(window_start_iso: str) -> str:
    from papier.time_utils import parse_iso, iso
    return iso(parse_iso(window_start_iso) + timedelta(hours=1))
