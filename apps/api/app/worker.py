"""Runs background jobs: `python -m app.worker`."""

import logging
import signal
import subprocess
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
from app.analytics import runs
from app.core import process
from app.core.config import get_settings
from app.core.jobs import MAIN, lanes, next_lane, run_next
from app.core.status import BEAT_SECONDS, beat

# The modules with tasks are imported because that registers their jobs.

IDLE_SECONDS = 1.0
AFTER_A_BREAKDOWN = 10.0
ANALYSES = [sys.executable, "-m", "app.analytics"]
HEARTBEAT = Path(gettempdir()) / "analyzer-worker-heartbeat"

log = logging.getLogger("worker")


def analyse_apart(stop: threading.Event) -> bool:
    """Runs all waiting analyses in a process of their own, which then ends.

    Their libraries take more memory than the whole worker. Once loaded here, they
    would stay, and on a small server the next import would not fit any more.
    """
    child = subprocess.Popen(ANALYSES)  # noqa: S603
    while True:
        try:
            code = child.wait(timeout=IDLE_SECONDS)
            break
        except subprocess.TimeoutExpired:
            HEARTBEAT.touch()
            if stop.is_set():  # its job stays in the queue
                child.terminate()
    if code and not stop.is_set():
        log.error("The process of the analyses ended with code %s", code)
        stop.wait(AFTER_A_BREAKDOWN)
    return code == 0


def oldest(stop: threading.Event) -> bool:
    """Runs the job that has waited longest: one of the main lane, or the analyses.
    A report relies on this order. It goes behind the analyses that it needs."""
    lane = next_lane(MAIN, runs.LANE)
    if lane == runs.LANE and (analyse_apart(stop) or stop.is_set()):
        return True
    return lane is not None and run_next(MAIN)


def work(lane: str, stop: threading.Event) -> None:
    """Runs the jobs of one lane, one after the other, until it is told to stop."""
    while not stop.is_set():
        try:
            worked = oldest(stop) if lane == MAIN else run_next(lane)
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
    how_many = {app.assistant.tasks.LANE: get_settings().questions_at_once}
    own = {MAIN, runs.LANE}  # see `oldest`
    return [lane for lane in lanes() if lane not in own for _ in range(how_many.get(lane, 1))]


def main() -> None:
    process.set_up()
    # Its client writes a line for every request, also when all is well.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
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
