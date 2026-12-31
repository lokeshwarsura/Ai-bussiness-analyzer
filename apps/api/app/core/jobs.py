"""Background jobs, kept in a Postgres table.

Each kind of job runs in a lane. The lanes do not wait for each other, so a
question to the assistant is not stuck behind a long import.

Claiming a job adds an attempt and commits first. If the job then takes the
whole process down, the attempt still counts, so a poisonous file stops after
MAX_ATTEMPTS instead of looping for ever.
"""

import logging
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import ColumnElement, func, select, update
from sqlalchemy.orm import Session

from app.core.db import enter_organisation, new_session, worker_engine, worker_session
from app.core.models import Job

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3

Handler = Callable[[Session, dict[str, Any]], None]
FailureHandler = Callable[[Session, dict[str, Any], str], None]

MAIN = "main"

_handlers: dict[str, tuple[Handler, FailureHandler]] = {}
_lanes: dict[str, str] = {}
# Between adding the attempt and holding the job, another thread could take the
# same job and add an attempt that was never made.
_taking = threading.Lock()


def register(kind: str, handler: Handler, on_failure: FailureHandler, lane: str = MAIN) -> None:
    _handlers[kind] = (handler, on_failure)
    _lanes[kind] = lane


def enqueue(session: Session, organisation_id: uuid.UUID, kind: str, **payload: Any) -> None:
    session.add(Job(organisation_id=organisation_id, kind=kind, payload=payload))


def _in_lane(lane: str) -> ColumnElement[bool]:
    if lane == MAIN:  # also a kind that this version does not know
        return Job.kind.not_in([kind for kind, other in _lanes.items() if other != MAIN])
    return Job.kind.in_([kind for kind, other in _lanes.items() if other == lane])


@dataclass(frozen=True)
class _Taken:
    id: int
    organisation_id: uuid.UUID
    kind: str
    payload: dict[str, Any]
    attempts: int


def _take(lane: str) -> _Taken | None:
    """The next job, with one more attempt."""
    with worker_session() as session:
        job = session.scalars(
            select(Job)
            .where(Job.status == "queued", _in_lane(lane))
            .order_by(Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return None
        job.attempts += 1
        taken = _Taken(job.id, job.organisation_id, job.kind, dict(job.payload), job.attempts)
        session.commit()
        return taken


def _hold(job: _Taken) -> Session | None:
    """A session that locks the job while it runs. If this process dies, the lock
    is released and another worker can pick the job up."""
    session = new_session(worker_engine())
    locked = session.scalars(
        select(Job)
        .where(Job.id == job.id, Job.status == "queued")
        .with_for_update(skip_locked=True)
    ).first()
    if locked is None:
        session.close()
        return None
    return session


def run_next(lane: str = MAIN) -> bool:
    """Run one job. Returns False when there is none in this lane."""
    with _taking:
        job = _take(lane)
        if job is None:
            return False
        too_often = job.attempts > MAX_ATTEMPTS
        session = None if too_often else _hold(job)
    if too_often:
        _fail(job, "This kept failing and was stopped.")
        return True
    if session is None:  # another process was faster
        return True

    if job.kind not in _handlers:
        log.error("Job %s has the kind %s, which this version does not know", job.id, job.kind)
        session.close()
        _fail(job, "This version does not know this kind of job.")
        return True
    handler, _ = _handlers[job.kind]
    try:
        with session:
            enter_organisation(session, job.organisation_id)
            handler(session, job.payload)
            session.execute(
                update(Job)
                .where(Job.id == job.id)
                .values(status="done", finished_at=func.now(), error=None)
            )
            session.commit()
    except MemoryError:
        log.warning("Job %s (%s) needs more memory than this server has", job.id, job.kind)
        _fail(
            job, "This is too much data for the memory of this server. Split it into smaller files."
        )
    except Exception:
        log.exception("Job %s (%s) failed", job.id, job.kind)
        _fail(job, "Something went wrong on our side. Nothing was changed. Please try again.")
    return True


def _fail(job: _Taken, message: str) -> None:
    with worker_session(job.organisation_id) as session:
        if job.kind in _handlers:
            _, on_failure = _handlers[job.kind]
            on_failure(session, job.payload, message)
        session.execute(
            update(Job)
            .where(Job.id == job.id)
            .values(status="failed", finished_at=func.now(), error=message)
        )
        session.commit()


def lanes() -> list[str]:
    return sorted({MAIN, *_lanes.values()})


def run_all() -> int:
    """Everything that is waiting, in every lane."""
    count = 0
    while any(run_next(lane) for lane in lanes()):
        count += 1
    return count
