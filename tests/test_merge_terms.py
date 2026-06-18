from papier.scoring.base import EVENT_FLAGS, ChunkScore, Term
from papier.scoring.merge import DEFAULT_TERM_STOPLIST, merge_chunks


def _flags(**kw):
    out = {f: 0 for f in EVENT_FLAGS}
    out.update(kw)
    return out


def _chunk(article_count=5, terms=(), sentiment=0.0, materiality=0.5, geo_risk=0.0):
    return ChunkScore(
        sentiment=sentiment,
        materiality=materiality,
        geo_risk=geo_risk,
        flags=_flags(),
        article_count=article_count,
        terms=tuple(terms),
    )


def test_terms_dedupe_and_average_across_chunks():
    a = _chunk(article_count=10, terms=[Term("export-control", 0.9, -0.8)])
    b = _chunk(article_count=5, terms=[Term("export-control", 0.6, -0.4)])
    merged = merge_chunks([a, b])
    by_term = {t.term: t for t in merged.terms}
    et = by_term["export-control"]
    # weight: (0.9*10 + 0.6*5) / 15 = 0.8
    # sentiment: (-0.8*10 + -0.4*5) / 15 = -0.667
    assert abs(et.weight - 0.8) < 1e-9
    assert abs(et.term_sentiment + 0.6666666) < 1e-3


def test_terms_sorted_by_weight_desc_and_capped():
    terms = [Term(f"term-{i}", weight=i / 30, term_sentiment=0.0) for i in range(1, 30)]
    a = _chunk(article_count=1, terms=terms)
    merged = merge_chunks([a], term_cap=5)
    weights = [t.weight for t in merged.terms]
    assert weights == sorted(weights, reverse=True)
    assert len(merged.terms) == 5


def test_terms_below_min_weight_dropped():
    a = _chunk(article_count=1, terms=[
        Term("strong-term", 0.5, 0.0),
        Term("weak-term", 0.05, 0.0),
    ])
    merged = merge_chunks([a], term_min_weight=0.1)
    out_terms = {t.term for t in merged.terms}
    assert "strong-term" in out_terms
    assert "weak-term" not in out_terms


def test_stoplist_terms_dropped_even_at_high_weight():
    a = _chunk(article_count=1, terms=[
        Term("stock", 0.95, 0.5),     # in default stoplist
        Term("export-control", 0.4, -0.6),
    ])
    merged = merge_chunks([a])
    out = {t.term for t in merged.terms}
    assert "stock" not in out
    assert "export-control" in out


def test_no_terms_emitted_when_chunks_have_none():
    a = _chunk(article_count=1, terms=[])
    merged = merge_chunks([a])
    assert merged.terms == ()
