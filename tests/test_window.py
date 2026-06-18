from tests._factories import article

from papier.pipeline.window import group_by_symbol_window, window_end_iso


def test_articles_in_same_hour_share_a_window():
    a1 = article("h1", minutes=5)
    a2 = article("h2", minutes=55)
    buckets = group_by_symbol_window([a1, a2])
    assert list(buckets.keys()) == [("AAPL", "2026-06-18T14:00:00Z")]
    assert len(buckets[("AAPL", "2026-06-18T14:00:00Z")]) == 2


def test_articles_in_different_hours_split():
    a1 = article("h1", minutes=5, hour_base=14)
    a2 = article("h2", minutes=5, hour_base=15)
    buckets = group_by_symbol_window([a1, a2])
    assert set(buckets.keys()) == {
        ("AAPL", "2026-06-18T14:00:00Z"),
        ("AAPL", "2026-06-18T15:00:00Z"),
    }


def test_multi_symbol_article_appears_in_each_symbol_window():
    a = article("partnership", symbols=("AAPL", "MSFT"))
    buckets = group_by_symbol_window([a])
    assert set(buckets.keys()) == {
        ("AAPL", "2026-06-18T14:00:00Z"),
        ("MSFT", "2026-06-18T14:00:00Z"),
    }


def test_universe_filter_drops_off_universe_symbols():
    a = article("partnership", symbols=("AAPL", "MSFT"))
    buckets = group_by_symbol_window([a], universe={"AAPL"})
    assert set(buckets.keys()) == {("AAPL", "2026-06-18T14:00:00Z")}


def test_window_end_iso_advances_one_hour():
    assert window_end_iso("2026-06-18T14:00:00Z") == "2026-06-18T15:00:00Z"
