from collections import defaultdict, deque
from dataclasses import dataclass

from papier.sources.base import Article


@dataclass(frozen=True)
class WindowPlan:
    chunks: list[list[Article]]
    truncated: bool
    kept_count: int
    source_count: int
    dropped: list[Article]


def cap_and_chunk(
    articles: list[Article],
    chunk_size_max: int,
    chunks_per_window_max: int,
) -> WindowPlan:
    """Cap a window's articles to chunk_size_max * chunks_per_window_max items
    with a soft preference for outlet diversity, then split into chunks.

    Selection (when over cap): round-robin draw from per-outlet buckets, each
    bucket sorted by published_at desc (newest first). This biases toward recency
    while preventing one wire syndication from dominating.

    Within-chunk order: published_at ascending (oldest first), so the model sees
    the article timeline naturally.
    """
    n = max(1, chunk_size_max)
    cap = n * max(1, chunks_per_window_max)
    total = len(articles)
    truncated = total > cap
    dropped: list[Article] = []

    if not truncated:
        selected = list(articles)
    else:
        by_outlet: dict[str, deque[Article]] = defaultdict(deque)
        for a in sorted(articles, key=lambda a: a.published_at, reverse=True):
            by_outlet[a.outlet or "_unknown"].append(a)

        selected = []
        keys = list(by_outlet.keys())
        i = 0
        while len(selected) < cap and any(by_outlet[k] for k in keys):
            k = keys[i % len(keys)]
            if by_outlet[k]:
                selected.append(by_outlet[k].popleft())
            i += 1
        kept_ids = {(a.source, a.source_id) for a in selected}
        dropped = [a for a in articles if (a.source, a.source_id) not in kept_ids]

    selected.sort(key=lambda a: a.published_at)
    chunks: list[list[Article]] = [selected[i : i + n] for i in range(0, len(selected), n)]
    source_count = len({a.outlet for a in selected if a.outlet})
    return WindowPlan(
        chunks=chunks,
        truncated=truncated,
        kept_count=len(selected),
        source_count=source_count,
        dropped=dropped,
    )
