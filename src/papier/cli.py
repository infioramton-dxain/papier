from datetime import datetime, timezone
from pathlib import Path

import typer

from papier import config as config_module
from papier import log as log_module

app = typer.Typer(add_completion=False, no_args_is_help=True, help="PAPIER sentiment service")


def _parse_dt(s: str) -> datetime:
    s = s.strip()
    try:
        if "T" in s:
            return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(timezone.utc)
        return datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    except ValueError as e:
        raise typer.BadParameter(f"could not parse datetime '{s}': {e}")


def _load(config_path: Path | None) -> "config_module.Config":
    cfg = config_module.load(config_path or "config.toml")
    log_module.setup(cfg.paths.log)
    return cfg


@app.command("init-db")
def init_db(
    config: Path = typer.Option(None, "--config", "-c", help="Path to config.toml"),
):
    """Create the SQLite schema (idempotent)."""
    cfg = _load(config)
    from papier.store.sqlite_store import SqliteStore
    store = SqliteStore(cfg.paths.db)
    store.init()
    store.close()
    typer.echo(f"Initialized DB at {cfg.paths.db}")


@app.command("estimate")
def estimate(
    start: str = typer.Option(..., "--start", help="UTC date or ISO datetime"),
    end: str = typer.Option(..., "--end", help="UTC date or ISO datetime"),
    symbol_sample: int = typer.Option(None, "--symbol-sample", help="Random-sample N symbols"),
    symbols_file: Path = typer.Option(
        None, "--symbols-file",
        help="Override symbols list (CSV with optional 'symbol' header). Defaults to config paths.symbols_csv.",
    ),
    config: Path = typer.Option(None, "--config", "-c"),
):
    """Count articles + windows, time a sample, project backfill wall-clock. No DB writes."""
    cfg = _load(config)
    from papier.runs import estimate as estimate_run
    estimate_run.run(
        cfg, _parse_dt(start), _parse_dt(end),
        symbol_sample=symbol_sample, symbols_path=symbols_file,
    )


@app.command("backfill")
def backfill(
    start: str = typer.Option(..., "--start"),
    end: str = typer.Option(..., "--end"),
    symbols_file: Path = typer.Option(
        None, "--symbols-file",
        help="Override symbols list (CSV with optional 'symbol' header). Defaults to config paths.symbols_csv.",
    ),
    config: Path = typer.Option(None, "--config", "-c"),
):
    """Score a historical date range. Resumable via checkpoint."""
    cfg = _load(config)
    from papier.runs import backfill as backfill_run
    backfill_run.run(cfg, _parse_dt(start), _parse_dt(end), symbols_path=symbols_file)


@app.command("run-once")
def run_once(
    config: Path = typer.Option(None, "--config", "-c"),
):
    """Score new closed windows since the last checkpoint, then exit."""
    cfg = _load(config)
    from papier.runs import run_once as run_once_run
    run_once_run.run(cfg)


@app.command("loop")
def loop(
    interval: int = typer.Option(3600, "--interval", help="Seconds between run-once calls"),
    config: Path = typer.Option(None, "--config", "-c"),
):
    """Run run-once on a timer (local testing). Use cron/systemd for production."""
    cfg = _load(config)
    from papier.runs import loop as loop_run
    loop_run.run(cfg, interval_seconds=interval)


if __name__ == "__main__":
    app()
