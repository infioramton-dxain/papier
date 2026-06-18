from papier.scoring.base import EVENT_FLAGS, ChunkScore
from papier.scoring.merge import merge_chunks


def _flags(**kw) -> dict[str, int]:
    out = {f: 0 for f in EVENT_FLAGS}
    out.update(kw)
    return out


def test_sentiment_is_article_count_weighted():
    c1 = ChunkScore(sentiment=0.8, materiality=0.5, geo_risk=0.0, flags=_flags(), article_count=15)
    c2 = ChunkScore(sentiment=-0.2, materiality=0.5, geo_risk=0.0, flags=_flags(), article_count=5)
    merged = merge_chunks([c1, c2])
    # (0.8*15 + -0.2*5) / 20 = (12 - 1) / 20 = 0.55
    assert abs(merged.sentiment - 0.55) < 1e-9


def test_materiality_and_geo_risk_take_max():
    c1 = ChunkScore(sentiment=0.0, materiality=0.2, geo_risk=0.1, flags=_flags(), article_count=10)
    c2 = ChunkScore(sentiment=0.0, materiality=0.9, geo_risk=0.7, flags=_flags(), article_count=1)
    merged = merge_chunks([c1, c2])
    assert merged.materiality == 0.9
    assert merged.geo_risk == 0.7


def test_flags_are_ored():
    c1 = ChunkScore(sentiment=0.0, materiality=0.0, geo_risk=0.0,
                    flags=_flags(mna=1), article_count=10)
    c2 = ChunkScore(sentiment=0.0, materiality=0.0, geo_risk=0.0,
                    flags=_flags(guidance=1), article_count=10)
    merged = merge_chunks([c1, c2])
    assert merged.flags["mna"] == 1
    assert merged.flags["guidance"] == 1
    assert merged.flags["litigation"] == 0
