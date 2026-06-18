import logging
import time

from papier.config import Config
from papier.runs import run_once

log = logging.getLogger(__name__)


def run(cfg: Config, interval_seconds: int = 3600) -> None:
    print(f"Loop mode: running run-once every {interval_seconds}s. Ctrl-C to stop.")
    while True:
        try:
            run_once.run(cfg)
        except KeyboardInterrupt:
            print("Interrupted; exiting.")
            return
        except Exception as e:
            log.exception("loop iteration error: %s", e)
        time.sleep(interval_seconds)
