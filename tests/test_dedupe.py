from tests._factories import article

from papier.pipeline.dedupe import dedupe_articles, normalize_title, title_hash


def test_normalize_title_strips_punct_and_case():
    a = normalize_title("Apple Inc. Reports Record Q2!")
    b = normalize_title("apple   inc   reports record q2")
    assert a == b


def test_title_hash_collides_on_syndicated_titles():
    h1 = title_hash("Apple Inc. Reports Record Q2!")
    h2 = title_hash("apple inc reports record Q2")
    assert h1 == h2


def test_dedupe_keeps_earliest_by_published_at():
    a1 = article("Apple Beats Estimates", minutes=10, outlet="Reuters", source_id="r1")
    a2 = article("apple beats estimates!", minutes=5, outlet="WSJ", source_id="w1")
    a3 = article("Different Story", minutes=20, outlet="Bloomberg", source_id="b1")
    kept, dropped = dedupe_articles([a1, a2, a3])
    kept_ids = {a.source_id for a in kept}
    dropped_ids = {a.source_id for a in dropped}
    assert "w1" in kept_ids  # earliest of the dupe pair
    assert "r1" in dropped_ids
    assert "b1" in kept_ids
    assert len(kept) == 2
