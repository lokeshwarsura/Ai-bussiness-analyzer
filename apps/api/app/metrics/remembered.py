"""Answers that are kept in memory until the company's data changes.

A figure is a result of three things: the imports that count, the company's
settings and the question. All three are in the key, so an import, an undone
import or a changed setting makes a new key, and no old answer can be found.
"""

import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import fields
from functools import wraps
from inspect import signature
from threading import Lock
from time import monotonic
from typing import Any

from fastapi import APIRouter, Response
from pydantic import TypeAdapter
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import aggregate_order_by
from sqlalchemy.orm import Session

from app.core.models import Organisation, Upload
from app.organisations.context import OrgContext

LIMIT = 24 * 1024 * 1024
OVERHEAD = 1024
"""Bytes for the key of an answer, roughly."""
AGE = 60 * 60
"""Seconds. Only so that a company which nobody opens does not stay in memory."""
PATIENCE = 10
"""Seconds to wait for somebody else who asked the same, before calculating it too."""

type Key = tuple[Any, ...]


class Memory:
    """The answers asked for last, up to a number of bytes. A key starts with the company."""

    def __init__(self, limit: int = LIMIT, age: float = AGE) -> None:
        self.limit, self.age = limit, age
        self.kept: OrderedDict[Key, tuple[float, bytes]] = OrderedDict()
        self.size = 0
        self._lock = Lock()

    def find(self, key: Key) -> bytes | None:
        with self._lock:
            since, answer = self.kept.get(key, (0.0, None))
            if answer is None:
                return None
            if monotonic() - since > self.age:
                self._drop(key)
                return None
            self.kept.move_to_end(key)
            return answer

    def keep(self, key: Key, answer: bytes) -> None:
        if len(answer) + OVERHEAD > self.limit:
            return
        with self._lock:
            self._drop(key)
            self.kept[key] = (monotonic(), answer)
            self.size += len(answer) + OVERHEAD
            while self.size > self.limit:
                self._drop(next(iter(self.kept)))

    def forget(self, organisation_id: uuid.UUID) -> None:
        with self._lock:
            for key in [key for key in self.kept if key[0] == organisation_id]:
                self._drop(key)

    def clear(self) -> None:
        with self._lock:
            self.kept.clear()
            self.size = 0

    def _drop(self, key: Key) -> None:
        if found := self.kept.pop(key, None):
            self.size -= len(found[1]) + OVERHEAD


MEMORY = Memory()
_calculating = [Lock() for _ in range(64)]


def _imports(db: Session, organisation: Organisation) -> str | None:
    """Which imports count now. An undone one stays in the list, because it never
    counts again. So a list that was true once cannot become true a second time."""
    each = func.concat(Upload.id, Upload.status)
    return db.scalar(
        select(func.md5(func.string_agg(each, aggregate_order_by(",", Upload.id)))).where(
            Upload.organisation_id == organisation.id, Upload.status.in_(("committed", "undone"))
        )
    )


def _settings(organisation: Organisation) -> Key:
    return tuple(getattr(organisation, column.key) for column in Organisation.__table__.columns)


def _question(asked: dict[str, Any]) -> tuple[OrgContext, Key]:
    """Who asks, and what. Chosen dates and filters carry the context with them."""
    context, question = None, []
    for name, value in asked.items():
        if isinstance(value, OrgContext):
            context = value
        elif hasattr(value, "context"):
            context = value.context
            question += [
                (field.name, getattr(value, field.name))
                for field in fields(value)
                if field.name != "context"
            ]
        else:
            question.append((name, value))
    if context is None:
        raise TypeError("Only the answers about one company can be kept.")
    return context, tuple(question)


def remembered[F: Callable[..., Any]](router: APIRouter, path: str) -> Callable[[F], F]:
    """`router.get(path)` for a route whose answer depends on imports, settings and
    the question only: not on who asks, on an analysis of the worker, or on today's
    date. The function itself stays as it is, for reports and the assistant."""

    def add(route: F) -> F:
        router.get(path)(_kept(route))
        return route

    return add


def _kept(route: Callable[..., Any]) -> Callable[..., Response]:
    shape = TypeAdapter(signature(route).return_annotation)

    @wraps(route)
    def answer(**asked: Any) -> Response:
        # Membership was checked before this, when the context was made.
        context, question = _question(asked)
        db, organisation = context.db, context.organisation
        data = (organisation.id, _imports(db, organisation), _settings(organisation))
        key = (*data, route.__module__, route.__name__, question)
        found = MEMORY.find(key)
        if found is None:
            # When many people open a screen after an import, one calculation is enough.
            lock = _calculating[hash(key) % len(_calculating)]
            alone = lock.acquire(timeout=PATIENCE)
            try:
                found = MEMORY.find(key)
                if found is None:
                    # If an import ends right now, this may mix old and new. Then its
                    # key is out of date too, and nobody asks for it again.
                    found = shape.dump_json(route(**asked), by_alias=True)
                    MEMORY.keep(key, found)
            finally:
                if alone:
                    lock.release()
        return Response(found, media_type="application/json")

    return answer
