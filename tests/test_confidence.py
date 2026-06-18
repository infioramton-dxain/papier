from papier.config import ConfidenceCfg
from papier.scoring.confidence import derive_confidence


CFG = ConfidenceCfg(
    weight_count=0.4,
    weight_sources=0.3,
    weight_agreement=0.3,
    log_count_norm=10.0,
    source_count_norm=4.0,
)


def test_zero_articles_returns_zero():
    assert derive_confidence(0, 0, [], CFG) == 0.0


def test_single_article_single_source_is_modest():
    c = derive_confidence(article_count=1, source_count=1, chunk_sentiments=[0.5], cfg=CFG)
    assert 0.3 < c < 0.7


def test_many_articles_many_sources_full_agreement_is_high():
    c = derive_confidence(article_count=20, source_count=8, chunk_sentiments=[0.5, 0.5, 0.5], cfg=CFG)
    assert c > 0.9


def test_disagreement_penalizes_confidence():
    high_agree = derive_confidence(10, 4, [0.5, 0.5, 0.5], CFG)
    low_agree = derive_confidence(10, 4, [-1.0, 1.0, -1.0, 1.0], CFG)
    assert low_agree < high_agree


def test_clamped_to_unit_interval():
    c = derive_confidence(1000, 1000, [0.5] * 10, CFG)
    assert 0.0 <= c <= 1.0
