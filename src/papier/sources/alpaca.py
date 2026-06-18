import logging
import time
from datetime import datetime
from typing import Iterator

from papier.sources.base import Article
from papier.time_utils import to_utc

log = logging.getLogger(__name__)


class AlpacaNewsSource:
    """Alpaca News API adapter via alpaca-py SDK.

    Historical reach: years (per Alpaca docs). Live: yes.
    """

    name = "alpaca"

    def __init__(self, api_key: str, api_secret: str, rate_limit_per_min: int = 200):
        if not api_key or not api_secret:
            raise ValueError("ALPACA_API_KEY and ALPACA_API_SECRET must be set")
        from alpaca.data.historical.news import NewsClient

        self._client = NewsClient(api_key=api_key, secret_key=api_secret)
        self._min_interval_s = 60.0 / max(1, rate_limit_per_min)
        self._last_call_at: float | None = None

    def _throttle(self) -> None:
        if self._last_call_at is None:
            self._last_call_at = time.monotonic()
            return
        elapsed = time.monotonic() - self._last_call_at
        if elapsed < self._min_interval_s:
            time.sleep(self._min_interval_s - elapsed)
        self._last_call_at = time.monotonic()

    def fetch(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
    ) -> Iterator[Article]:
        from alpaca.data.requests import NewsRequest

        start = to_utc(start)
        end = to_utc(end)
        page_token: str | None = None
        while True:
            self._throttle()
            req = NewsRequest(
                symbols=symbol,
                start=start,
                end=end,
                limit=50,
                include_content=True,
                page_token=page_token,
            )
            try:
                resp = self._client.get_news(req)
            except Exception as e:
                log.warning("alpaca fetch error for %s: %s", symbol, e)
                return

            items = resp.news if hasattr(resp, "news") else resp.data.get("news", [])
            for n in items:
                yield _to_article(n, requested_symbol=symbol)

            page_token = getattr(resp, "next_page_token", None)
            if not page_token:
                return


def _to_article(n, requested_symbol: str) -> Article:
    syms_raw = getattr(n, "symbols", None) or [requested_symbol]
    symbols = tuple(s.upper() for s in syms_raw)
    headline = getattr(n, "headline", "") or ""
    summary = getattr(n, "summary", "") or ""
    url = getattr(n, "url", "") or ""
    # Alpaca News is largely a Benzinga firehose: n.source is "benzinga" for every
    # article, so it's useless for diversity. n.author varies meaningfully
    # ("Benzinga Newsdesk", named reporters, etc.) and is a better proxy for
    # editorial variety within the window. Fall back to source if author is empty.
    outlet = (getattr(n, "author", "") or getattr(n, "source", "") or "").strip()
    source_id = str(getattr(n, "id", "") or "")
    created_at = getattr(n, "created_at", None) or getattr(n, "published_at", None)
    published_at = to_utc(created_at)
    return Article(
        source="alpaca",
        source_id=source_id,
        symbols=symbols,
        published_at=published_at,
        headline=headline.strip(),
        summary=summary.strip(),
        url=url,
        outlet=outlet,
    )
