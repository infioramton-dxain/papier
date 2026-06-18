from papier.scoring.base import EVENT_FLAGS, ChunkScore, MergedScore


def merge_chunks(chunks: list[ChunkScore]) -> MergedScore:
    """Merge per-chunk scores into a single per-window score.

    sentiment   = article-count-weighted mean across chunks
    materiality = max across chunks (worst case wins)
    geo_risk    = max across chunks (worst case wins)
    flags       = OR across chunks (any chunk flag fires the window flag)
    """
    if not chunks:
        raise ValueError("merge_chunks requires at least one ChunkScore")

    total_weight = sum(max(1, c.article_count) for c in chunks)
    sentiment = sum(c.sentiment * max(1, c.article_count) for c in chunks) / total_weight
    materiality = max(c.materiality for c in chunks)
    geo_risk = max(c.geo_risk for c in chunks)
    flags: dict[str, int] = {f: 0 for f in EVENT_FLAGS}
    for c in chunks:
        for f in EVENT_FLAGS:
            if c.flags.get(f, 0):
                flags[f] = 1
    return MergedScore(
        sentiment=max(-1.0, min(1.0, sentiment)),
        materiality=max(0.0, min(1.0, materiality)),
        geo_risk=max(0.0, min(1.0, geo_risk)),
        flags=flags,
    )
