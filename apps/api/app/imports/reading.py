"""Places for whole files in memory. A small server has only one."""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from threading import BoundedSemaphore

from fastapi import HTTPException

from app.core.config import get_settings

PATIENCE = 5.0
"""Seconds to wait for a place."""


@lru_cache
def places() -> BoundedSemaphore:
    return BoundedSemaphore(get_settings().uploads_at_once)


@contextmanager
def a_place() -> Iterator[None]:
    if not places().acquire(timeout=PATIENCE):
        raise HTTPException(503, "Other files are being read right now. Try again in a moment.")
    try:
        yield
    finally:
        places().release()
