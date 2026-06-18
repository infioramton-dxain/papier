from collections import defaultdict

from papier.scoring.base import EVENT_FLAGS, ChunkScore, MergedScore, Term

DEFAULT_TERM_STOPLIST = frozenset({
    "stock", "shares", "company", "report", "news", "market", "update", "today",
    "tomorrow", "yesterday", "the", "and", "for", "with", "from", "this", "that",
})


def merge_chunks(
    chunks: list[ChunkScore],
    *,
    term_cap: int = 20,
    term_min_weight: float = 0.1,
    term_stoplist: frozenset[str] = DEFAULT_TERM_STOPLIST,
) -> MergedScore:
    """Merge per-chunk scores into a single per-window score.

    sentiment       = article-count-weighted mean across chunks
    materiality     = max across chunks (worst case wins)
    geo_risk        = max across chunks (worst case wins)
    flags           = OR across chunks (any chunk flag fires the window flag)
    terms           = dedupe by term string. Each unique term's merged weight and
                      term_sentiment are article-count-weighted means across the
                      chunks that contained it. Sorted by weight desc, capped at
                      term_cap, terms below term_min_weight or in stoplist dropped.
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

    weight_acc: dict[str, float] = defaultdict(float)
    sent_acc: dict[str, float] = defaultdict(float)
    n_acc: dict[str, int] = defaultdict(int)
    for c in chunks:
        ac = max(1, c.article_count)
        for t in c.terms:
            if t.term in term_stoplist:
                continue
            weight_acc[t.term] += t.weight * ac
            sent_acc[t.term] += t.term_sentiment * ac
            n_acc[t.term] += ac

    merged_terms = []
    for term, n in n_acc.items():
        w = weight_acc[term] / n
        if w < term_min_weight:
            continue
        s = sent_acc[term] / n
        merged_terms.append(Term(term=term, weight=w, term_sentiment=max(-1.0, min(1.0, s))))
    merged_terms.sort(key=lambda t: t.weight, reverse=True)
    merged_terms = merged_terms[:term_cap]

    return MergedScore(
        sentiment=max(-1.0, min(1.0, sentiment)),
        materiality=max(0.0, min(1.0, materiality)),
        geo_risk=max(0.0, min(1.0, geo_risk)),
        flags=flags,
        terms=tuple(merged_terms),
    )
