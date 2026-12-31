import subprocess
import sys

import pytest


@pytest.mark.skipif(sys.platform != "linux", reason="Only Linux limits the memory of a process")
def test_the_worker_cannot_take_more_memory_than_it_may():
    code = (
        "from app.worker import limit_memory\n"
        "limit_memory(400)\n"
        "try: bytearray(600 * 1024 * 1024)\n"
        "except MemoryError: print('refused')\n"
    )
    done = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code], capture_output=True, text=True, timeout=60
    )
    assert done.stdout.strip() == "refused", done.stderr
