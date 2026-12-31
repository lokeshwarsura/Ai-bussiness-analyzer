import os
import subprocess
import sys
import threading
import time

import pytest

from app import worker
from app.analytics import runs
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
    assert {MAIN, runs.LANE, *beside} == set(lanes())
    assert runs.LANE not in beside  # it gets a process, not a thread
    assert beside.count("assistant") == get_settings().questions_at_once
    assert beside.count("mail") == 1


def _instead(monkeypatch, code: str) -> None:
    monkeypatch.setattr(worker, "ANALYSES", [sys.executable, "-c", code])


def test_analyses_that_break_down_are_not_started_again_at_once(monkeypatch, caplog):
    _instead(monkeypatch, "raise SystemExit(3)")
    waited = []

    class Stop(threading.Event):
        def wait(self, timeout: float | None = None) -> bool:
            waited.append(timeout)
            return False

    assert worker.analyse_apart(Stop()) is False
    assert waited == [worker.AFTER_A_BREAKDOWN]
    assert "code 3" in caplog.text


def test_the_analyses_end_when_the_worker_is_told_to_stop(monkeypatch, caplog):
    _instead(monkeypatch, "import time; time.sleep(60)")
    stop = threading.Event()
    threading.Timer(0.3, stop.set).start()
    began = time.perf_counter()
    worker.analyse_apart(stop)
    assert time.perf_counter() - began < 20
    assert not caplog.records  # nothing broke down


def _python(code: str) -> str:
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        # What pytest added to the path is not known to a new process.
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
    )
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def test_the_process_of_the_analyses_loads_nothing_that_it_does_not_need():
    """It runs beside the worker, and both must fit into a small server."""
    large = {"anthropic", "fastapi", "openpyxl", "reportlab"}
    code = f"import sys, app.analytics.__main__; print({large} & set(sys.modules))"
    assert _python(code) == "set()"


@pytest.mark.skipif(sys.platform != "linux", reason="Only Linux limits the memory of a process")
def test_the_worker_cannot_take_more_memory_than_it_may():
    code = (
        "from app.core.process import limit_memory\n"
        "limit_memory(400)\n"
        "try: bytearray(600 * 1024 * 1024)\n"
        "except MemoryError: print('refused')\n"
    )
    assert _python(code) == "refused"


@pytest.mark.skipif(sys.platform != "linux", reason="Only Linux chooses by this number")
def test_when_the_server_is_full_the_analyses_are_stopped_first():
    code = (
        "from app.core.process import first_to_go\n"
        "first_to_go()\n"
        "print(open('/proc/self/oom_score_adj').read())\n"
    )
    assert _python(code) == "1000"
