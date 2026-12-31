import os
import subprocess
import sys
import threading

import pytest

from app import worker
from app.core.config import get_settings
from app.core.jobs import MAIN, lanes


def test_no_error_ends_the_sign_of_life(monkeypatch):
    """An import that uses up the memory can make any other thread fail, too."""
    stop, beats = threading.Event(), []

    def beat() -> None:
        beats.append(len(beats))
        if len(beats) == 1:
            raise MemoryError
        stop.set()

    monkeypatch.setattr(worker, "beat", beat)
    monkeypatch.setattr(worker, "BEAT_SECONDS", 0)
    worker.keep_beating(stop)
    assert beats == [0, 1]


def test_every_lane_has_somebody_who_works_in_it():
    beside = worker.lanes_beside()
    assert {MAIN, *beside} == set(lanes())
    assert beside.count("assistant") == get_settings().questions_at_once
    assert beside.count("mail") == 1


@pytest.mark.skipif(sys.platform != "linux", reason="Only Linux limits the memory of a process")
def test_the_worker_cannot_take_more_memory_than_it_may():
    code = (
        "from app.worker import limit_memory\n"
        "limit_memory(400)\n"
        "try: bytearray(600 * 1024 * 1024)\n"
        "except MemoryError: print('refused')\n"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        # What pytest added to the path is not known to a new process.
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert done.stdout.strip() == "refused", done.stderr
