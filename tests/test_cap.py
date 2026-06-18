from tests._factories import article

from papier.pipeline.cap import cap_and_chunk


def test_under_cap_no_truncation():
    arts = [article(f"h{i}", minutes=i, outlet=f"O{i%3}", source_id=f"s{i}") for i in range(30)]
    plan = cap_and_chunk(arts, chunk_size_max=20, chunks_per_window_max=5)
    assert plan.truncated is False
    assert plan.kept_count == 30
    assert len(plan.chunks) == 2
    # each chunk no bigger than chunk_size_max
    for c in plan.chunks:
        assert len(c) <= 20


def test_over_cap_truncates_and_diversifies_outlets():
    # 200 articles from 4 outlets, cap=100. Verify cap respected and outlet mix preserved.
    arts = [article(f"h{i}", minutes=i % 60, outlet=f"O{i%4}", source_id=f"s{i}") for i in range(200)]
    plan = cap_and_chunk(arts, chunk_size_max=20, chunks_per_window_max=5)
    assert plan.truncated is True
    assert plan.kept_count == 100
    outlets = {a.outlet for c in plan.chunks for a in c}
    assert outlets == {"O0", "O1", "O2", "O3"}
    # round-robin should not let one outlet dominate
    from collections import Counter
    counts = Counter(a.outlet for c in plan.chunks for a in c)
    assert max(counts.values()) - min(counts.values()) <= 1


def test_chunks_are_sorted_ascending_within():
    arts = [article(f"h{i}", minutes=i) for i in (5, 1, 10, 3, 7)]
    plan = cap_and_chunk(arts, chunk_size_max=20, chunks_per_window_max=5)
    times = [a.published_at for c in plan.chunks for a in c]
    assert times == sorted(times)
