from dataclasses import dataclass, field
from typing import Protocol

from papier.sources.base import Article


EVENT_FLAGS = (
    "contract_award",
    "guidance",
    "mna",
    "regulatory_export",
    "litigation",
    "analyst_action",
    "commodity_move",
)


@dataclass(frozen=True)
class Term:
    term: str
    weight: float
    term_sentiment: float


@dataclass(frozen=True)
class ChunkScore:
    sentiment: float
    materiality: float
    geo_risk: float
    flags: dict[str, int]
    article_count: int
    terms: tuple[Term, ...] = ()


@dataclass(frozen=True)
class MergedScore:
    sentiment: float
    materiality: float
    geo_risk: float
    flags: dict[str, int]
    terms: tuple[Term, ...] = ()


@dataclass(frozen=True)
class ScoreResult:
    merged: MergedScore | None
    sentiment_confidence: float | None
    status: str  # 'ok' | 'malformed_json'


class Scorer(Protocol):
    def score_chunk(self, symbol: str, articles: list[Article]) -> ChunkScore | None: ...
