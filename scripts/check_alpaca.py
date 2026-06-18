#!/usr/bin/env python3
"""Quick auth ping: confirms ALPACA_API_KEY/ALPACA_API_SECRET in .env work.

Usage:
    uv run python scripts/check_alpaca.py [SYMBOL]

Default SYMBOL = AAPL. Prints up to 3 recent headlines or an error.
"""

import os
import sys
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv


def main() -> int:
    load_dotenv()
    key = os.environ.get("ALPACA_API_KEY")
    secret = os.environ.get("ALPACA_API_SECRET")
    if not key or not secret:
        print("ERROR: ALPACA_API_KEY / ALPACA_API_SECRET not set in .env", file=sys.stderr)
        return 2

    sym = sys.argv[1] if len(sys.argv) > 1 else "AAPL"

    from alpaca.data.historical.news import NewsClient
    from alpaca.data.requests import NewsRequest

    client = NewsClient(api_key=key, secret_key=secret)
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=2)

    try:
        resp = client.get_news(NewsRequest(symbols=sym, start=start, end=end, limit=3))
    except Exception as e:
        print(f"ERROR talking to Alpaca: {e}", file=sys.stderr)
        return 1

    items = resp.news if hasattr(resp, "news") else resp.data.get("news", [])
    if not items:
        print(f"Auth OK, but no {sym} news in the last 2 days.")
        return 0

    print(f"Auth OK. Recent {sym} headlines:")
    for n in items:
        print(f"  {n.created_at}  |  {getattr(n, 'source', '?')}  |  {n.headline}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
