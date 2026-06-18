from dataclasses import dataclass
from datetime import datetime
from typing import Iterator, Protocol


@dataclass(frozen=True)
class Article:
    source: str
    source_id: str
    symbols: tuple[str, ...]
    published_at: datetime
    headline: str
    summary: str
    url: str
    outlet: str


class NewsSource(Protocol):
    name: str

    def fetch(
        self,
        symbol: str,
        start: datetime,
        end: datetime,
    ) -> Iterator[Article]: ...
