from datetime import datetime, timezone

from papier.sources.base import Article


def article(
    headline: str,
    minutes: int = 0,
    symbols: tuple[str, ...] = ("AAPL",),
    outlet: str = "Reuters",
    source_id: str | None = None,
    summary: str = "",
    hour_base: int = 14,
    day: int = 18,
) -> Article:
    dt = datetime(2026, 6, day, hour_base, minutes, 0, tzinfo=timezone.utc)
    return Article(
        source="alpaca",
        source_id=source_id or f"id-{hash((headline, minutes, symbols, outlet))}",
        symbols=symbols,
        published_at=dt,
        headline=headline,
        summary=summary,
        url=f"https://example.com/{headline[:10]}",
        outlet=outlet,
    )
