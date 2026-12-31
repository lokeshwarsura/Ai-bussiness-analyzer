"""How each process that works on jobs starts: its logs and its share of the memory."""

import logging
import sys
from pathlib import Path

from app.core import logs
from app.core.config import get_settings


def limit_memory(megabytes: int) -> None:
    """Makes a job that needs more fail with a MemoryError. Without it the system
    stops the whole process, and on a small server everything beside it."""
    if sys.platform == "linux":
        import resource

        limit = megabytes * 1024 * 1024
        resource.setrlimit(resource.RLIMIT_DATA, (limit, limit))


def first_to_go() -> None:
    """When the memory of the whole server is used up, the system stops one process.
    This makes it the one that calls this, and not the API or the worker beside it."""
    if sys.platform == "linux":
        Path("/proc/self/oom_score_adj").write_text("1000")


def set_up() -> None:
    logging.basicConfig(level=logging.INFO)
    logs.set_up()
    if get_settings().worker_memory_mb:
        limit_memory(get_settings().worker_memory_mb)
