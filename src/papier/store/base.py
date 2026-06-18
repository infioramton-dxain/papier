from typing import Protocol


class Store(Protocol):
    def init(self) -> None: ...
    def upsert_sentiment(self, row: dict) -> None: ...
    def get_checkpoint(self, source: str, symbol: str) -> dict | None: ...
    def set_checkpoint(
        self,
        source: str,
        symbol: str,
        last_scored_window_start: str | None,
        last_seen_published_at: str | None,
    ) -> None: ...
    def start_run(self, command: str) -> str: ...
    def end_run(self, run_id: str, rows_written: int, errors: int, notes: str | None) -> None: ...
    def log_dropped(
        self,
        source: str,
        source_id: str,
        symbol: str,
        published_at: str,
        reason: str,
    ) -> None: ...
