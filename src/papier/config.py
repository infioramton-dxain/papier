import os
import tomllib
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class PathsCfg:
    db: Path
    log: Path
    symbols_csv: Path


@dataclass(frozen=True)
class SourcesCfg:
    active: tuple[str, ...]
    alpaca_rate_limit_per_min: int


@dataclass(frozen=True)
class ScorerCfg:
    backend: str
    model: str
    host: str
    temperature: float
    timeout_seconds: int
    malformed_retry: int


@dataclass(frozen=True)
class WindowingCfg:
    hour_align: str
    chunk_size_max: int
    chunks_per_window_max: int


@dataclass(frozen=True)
class ConfidenceCfg:
    weight_count: float
    weight_sources: float
    weight_agreement: float
    log_count_norm: float
    source_count_norm: float


@dataclass(frozen=True)
class EstimateCfg:
    sample_windows: int
    warmup_windows: int


@dataclass(frozen=True)
class TermsCfg:
    cap: int
    min_weight: float


@dataclass(frozen=True)
class Secrets:
    alpaca_api_key: str | None
    alpaca_api_secret: str | None


@dataclass(frozen=True)
class Config:
    paths: PathsCfg
    sources: SourcesCfg
    scorer: ScorerCfg
    windowing: WindowingCfg
    confidence: ConfidenceCfg
    estimate: EstimateCfg
    terms: TermsCfg
    secrets: Secrets
    root: Path


def load(config_path: str | Path = "config.toml", root: str | Path | None = None) -> Config:
    cfg_path = Path(config_path)
    if not cfg_path.is_absolute():
        base = Path(root) if root else Path.cwd()
        cfg_path = base / cfg_path
    root_dir = Path(root) if root else cfg_path.parent

    with cfg_path.open("rb") as f:
        raw = tomllib.load(f)

    load_dotenv(root_dir / ".env", override=False)

    def p(rel: str) -> Path:
        rp = Path(rel)
        return rp if rp.is_absolute() else (root_dir / rp).resolve()

    paths = PathsCfg(
        db=p(raw["paths"]["db"]),
        log=p(raw["paths"]["log"]),
        symbols_csv=p(raw["paths"]["symbols_csv"]),
    )
    sources = SourcesCfg(
        active=tuple(raw["sources"]["active"]),
        alpaca_rate_limit_per_min=int(raw["sources"]["alpaca_rate_limit_per_min"]),
    )
    scorer = ScorerCfg(
        backend=raw["scorer"]["backend"],
        model=raw["scorer"]["model"],
        host=raw["scorer"]["host"],
        temperature=float(raw["scorer"]["temperature"]),
        timeout_seconds=int(raw["scorer"]["timeout_seconds"]),
        malformed_retry=int(raw["scorer"]["malformed_retry"]),
    )
    windowing = WindowingCfg(
        hour_align=raw["windowing"]["hour_align"],
        chunk_size_max=int(raw["windowing"]["chunk_size_max"]),
        chunks_per_window_max=int(raw["windowing"]["chunks_per_window_max"]),
    )
    confidence = ConfidenceCfg(
        weight_count=float(raw["confidence"]["weight_count"]),
        weight_sources=float(raw["confidence"]["weight_sources"]),
        weight_agreement=float(raw["confidence"]["weight_agreement"]),
        log_count_norm=float(raw["confidence"]["log_count_norm"]),
        source_count_norm=float(raw["confidence"]["source_count_norm"]),
    )
    estimate = EstimateCfg(
        sample_windows=int(raw["estimate"]["sample_windows"]),
        warmup_windows=int(raw["estimate"]["warmup_windows"]),
    )
    terms_raw = raw.get("terms", {})
    terms = TermsCfg(
        cap=int(terms_raw.get("cap", 20)),
        min_weight=float(terms_raw.get("min_weight", 0.1)),
    )
    secrets = Secrets(
        alpaca_api_key=os.getenv("ALPACA_API_KEY") or None,
        alpaca_api_secret=os.getenv("ALPACA_API_SECRET") or None,
    )
    return Config(paths, sources, scorer, windowing, confidence, estimate, terms, secrets, root_dir)


def score_source_id(scorer: ScorerCfg) -> str:
    return f"{scorer.backend}:{scorer.model}"
