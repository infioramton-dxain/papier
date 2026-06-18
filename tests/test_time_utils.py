from datetime import datetime, timezone

from papier.time_utils import hour_floor, iso, parse_iso, to_utc


def test_hour_floor_drops_minutes_and_seconds():
    dt = datetime(2026, 6, 18, 14, 37, 41, tzinfo=timezone.utc)
    assert hour_floor(dt) == datetime(2026, 6, 18, 14, 0, 0, tzinfo=timezone.utc)


def test_to_utc_naive_is_treated_as_utc():
    naive = datetime(2026, 6, 18, 14, 37, 0)
    assert to_utc(naive).tzinfo is timezone.utc


def test_iso_roundtrip():
    dt = datetime(2026, 6, 18, 14, 0, 0, tzinfo=timezone.utc)
    s = iso(dt)
    assert s.endswith("Z")
    assert parse_iso(s) == dt
