"""Runs background jobs: `python -m app.worker`."""

import logging
import signal
import sys
import threading
from pathlib import Path
from tempfile import gettempdir

from sqlalchemy.exc import OperationalError

import app.assistant.tasks
import app.demo
import app.imports.tasks
import app.organisations.mail
import app.reports.tasks
from app.core import logs
from app.core.config import get_settings
from app.core.jobs import MAIN, lanes, run_next
from app.core.status import BEAT_SECONDS, beat

# The modules with tasks are imported because that registers their jobs.

IDLE_SECONDS = 1.0
HEARTBEAT = Path(gettempdir()) / "analyzer-worker-heartbeat"

log = logging.getLogger("worker")


def limit_memory(megabytes: int) -> None:
    """Makes a job that needs more fail with a MemoryError. Without it the system
    stops the whole process, and on a small server everything beside it."""
    if sys.platform == "linux":
        import resource

        limit = megabytes * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))


def work(lane: str, stop: threading.Event) -> None:
    """Runs the jobs of one lane, one after the other, until it is told to stop."""
    while not stop.is_set():
        try:
            worked = run_next(lane)
            if lane == MAIN:
                HEARTBEAT.touch()
        except OperationalError:
            log.warning("The database is not reachable. Trying again.")
            worked = False
        if not worked:
            stop.wait(IDLE_SECONDS)


def keep_beating(stop: threading.Event) -> None:
    """Beside the lanes, because a long import would keep them from beating."""
    while not stop.is_set():
        try:
            beat()
        except Exception as problem:  # any error: without a beat the status page turns red
            log.warning("No sign of life was given (%s). Trying again.", type(problem).__name__)
        stop.wait(BEAT_SECONDS)


def lanes_beside() -> list[str]:
    """One entry for each thread beside the main lane."""
    several = {app.assistant.tasks.LANE: get_settings().questions_at_once}
    return [lane for lane in lanes() if lane != MAIN for _ in range(several.get(lane, 1))]


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    logs.set_up()
    # Its client writes a line for every request, also when all is well.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    if get_settings().worker_memory_mb:
        limit_memory(get_settings().worker_memory_mb)
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    broken: list[BaseException] = []

    def beside(lane: str) -> None:
        try:
            work(lane, stop)
        except BaseException as problem:
            # Without this the worker would go on and never answer again.
            log.exception("The lane %s broke down", lane)
            broken.append(problem)
            stop.set()

    threads = [
        threading.Thread(target=beside, args=(lane,), daemon=True) for lane in lanes_beside()
    ]
    for thread in threads:
        thread.start()
    threading.Thread(target=keep_beating, args=(stop,), daemon=True).start()
    log.info("Worker started")
    work(MAIN, stop)
    if broken:
        raise SystemExit(1)
    log.info("Worker stopped")


if __name__ == "__main__":
    main()
