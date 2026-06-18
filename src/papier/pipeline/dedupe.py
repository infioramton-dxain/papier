import hashlib
import re
import unicodedata
from typing import Iterable

from papier.sources.base import Article

_PUNCT = re.compile(r"[^\w\s]+", re.UNICODE)
_WS = re.compile(r"\s+")


def normalize_title(title: str) -> str:
    if not title:
        return ""
    t = unicodedata.normalize("NFKC", title).casefold()
    t = _PUNCT.sub(" ", t)
    t = _WS.sub(" ", t).strip()
    return t


def title_hash(title: str) -> str:
    norm = normalize_title(title)
    return hashlib.sha256(norm.encode("utf-8")).hexdigest()[:16]


def dedupe_articles(articles: Iterable[Article]) -> tuple[list[Article], list[Article]]:
    """Collapse near-duplicates by normalized-title hash.

    For each unique title hash, keep the earliest-published article (deterministic
    canonical choice; reflects the "first to wire" version of a syndicated story).
    Returns (kept, dropped).
    """
    seen: dict[str, Article] = {}
    order: list[str] = []
    drop_candidates: list[tuple[str, Article]] = []
    for a in articles:
        h = title_hash(a.headline)
        if not h or not a.headline:
            # if no headline, fall back to source_id so we don't conflate.
            h = f"_no_title_{a.source}_{a.source_id}"
        if h not in seen:
            seen[h] = a
            order.append(h)
        else:
            keep = seen[h]
            if a.published_at < keep.published_at:
                drop_candidates.append((h, keep))
                seen[h] = a
            else:
                drop_candidates.append((h, a))
    kept = [seen[h] for h in order]
    dropped = [a for _, a in drop_candidates]
    return kept, dropped
