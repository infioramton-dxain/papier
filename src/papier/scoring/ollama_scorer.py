import logging
import time

from pydantic import ValidationError

from papier.config import ScorerCfg
from papier.scoring.base import EVENT_FLAGS, ChunkScore, Term
from papier.scoring.prompts import SYSTEM_PROMPT, build_user_prompt
from papier.scoring.schema import ChunkScoreLLM
from papier.sources.base import Article

log = logging.getLogger(__name__)


class OllamaScorer:
    def __init__(self, cfg: ScorerCfg):
        from ollama import Client

        self._client = Client(host=cfg.host, timeout=cfg.timeout_seconds)
        self._model = cfg.model
        self._temperature = cfg.temperature
        self._retry = cfg.malformed_retry

    def score_chunk(self, symbol: str, articles: list[Article]) -> ChunkScore | None:
        if not articles:
            return None
        user = build_user_prompt(symbol, articles)
        last_err: str | None = None
        for attempt in range(self._retry + 1):
            try:
                t0 = time.monotonic()
                resp = self._client.chat(
                    model=self._model,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user},
                    ],
                    format="json",
                    options={"temperature": self._temperature},
                )
                dt = time.monotonic() - t0
                content = _extract_content(resp)
                parsed = ChunkScoreLLM.model_validate_json(content)
                log.debug("scored %s chunk (%d articles) in %.2fs", symbol, len(articles), dt)
                return ChunkScore(
                    sentiment=float(parsed.sentiment),
                    materiality=float(parsed.materiality),
                    geo_risk=float(parsed.geo_risk),
                    flags={f: int(getattr(parsed, f)) for f in EVENT_FLAGS},
                    article_count=len(articles),
                    terms=tuple(
                        Term(term=t.term, weight=float(t.weight), term_sentiment=float(t.term_sentiment))
                        for t in parsed.terms
                    ),
                )
            except ValidationError as e:
                last_err = f"validation: {e}"
                log.warning("malformed JSON on attempt %d for %s: %s", attempt + 1, symbol, e)
            except Exception as e:
                last_err = f"transport: {e}"
                log.warning("ollama error on attempt %d for %s: %s", attempt + 1, symbol, e)
        log.error("scoring failed for %s after %d attempts: %s", symbol, self._retry + 1, last_err)
        return None


def _extract_content(resp) -> str:
    msg = getattr(resp, "message", None)
    if msg is not None:
        return getattr(msg, "content", "") or ""
    if isinstance(resp, dict):
        return resp.get("message", {}).get("content", "") or ""
    return ""
