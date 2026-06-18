import math
import statistics

from papier.config import ConfidenceCfg


def derive_confidence(
    article_count: int,
    source_count: int,
    chunk_sentiments: list[float],
    cfg: ConfidenceCfg,
) -> float:
    """Deterministic confidence in [0, 1] from observable inputs.

    confidence = clip(0, 1,
        w_count    * log1p(article_count) / log1p(log_count_norm)
      + w_sources  * min(1, source_count / source_count_norm)
      + w_agreement* (1 - intra_window_stdev)
    )
    intra_window_stdev is computed on chunk sentiments; a single-chunk window
    assumes full agreement (stdev=0).
    """
    if article_count <= 0:
        return 0.0

    count_term = math.log1p(article_count) / math.log1p(max(1.0, cfg.log_count_norm))
    count_term = min(1.0, count_term)

    source_term = min(1.0, source_count / max(1.0, cfg.source_count_norm))

    if len(chunk_sentiments) >= 2:
        stdev = statistics.pstdev(chunk_sentiments)
        agreement = max(0.0, 1.0 - stdev)
    else:
        agreement = 1.0

    raw = (
        cfg.weight_count * count_term
        + cfg.weight_sources * source_term
        + cfg.weight_agreement * agreement
    )
    return max(0.0, min(1.0, raw))
