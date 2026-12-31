"""Runs background jobs: `python -m app.worker`."""

import logging
import signal
import threading
from pathlib import Path
from tempfile import gettempdir

from sqlalchemy.exc import OperationalError

import app.demo
import app.imports.tasks
import app.reports.tasks  # noqa: F401  (these modules register their jobs)
from app.core.jobs import run_next

IDLE_SECONDS = 1.0
HEARTBEAT = Path(gettempdir()) / "analyzer-worker-heartbeat"

log = logging.getLogger("worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    log.info("Worker started")
    while not stop.is_set():
        try:
            worked = run_next()
            HEARTBEAT.touch()
        except OperationalError:
            log.warning("The database is not reachable. Trying again.")
            worked = False
        if not worked:
            stop.wait(IDLE_SECONDS)
    log.info("Worker stopped")


if __name__ == "__main__":
    main()
