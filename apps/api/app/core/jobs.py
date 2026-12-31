"""Background jobs, kept in a Postgres table.

Claiming a job adds an attempt and commits first. If the job then takes the
whole process down, the attempt still counts, so a poisonous file stops after
MAX_ATTEMPTS instead of looping for ever.
"""

import logging
import uuid
from collections.abc import Callable
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.db import enter_organisation, worker_session
from app.core.models import Job

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3

Handler = Callable[[Session, dict[str, Any]], None]
FailureHandler = Callable[[Session, dict[str, Any], str], None]

_handlers: dict[str, tuple[Handler, FailureHandler]] = {}


def register(kind: str, handler: Handler, on_failure: FailureHandler) -> None:
    _handlers[kind] = (handler, on_failure)


def enqueue(session: Session, organisation_id: uuid.UUID, kind: str, **payload: Any) -> None:
    session.add(Job(organisation_id=organisation_id, kind=kind, payload=payload))


def run_next() -> bool:
    """Run one job. Returns False when the queue is empty."""
    with worker_session() as session:
        job = session.scalars(
            select(Job)
            .where(Job.status == "queued")
            .order_by(Job.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).first()
        if job is None:
            return False
        job.attempts += 1
        job_id, organisation_id = job.id, job.organisation_id
        kind, payload, attempts = job.kind, dict(job.payload), job.attempts
        session.commit()

    if attempts > MAX_ATTEMPTS:
        _fail(job_id, organisation_id, kind, payload, "This kept failing and was stopped.")
        return True

    handler, _ = _handlers[kind]
    try:
        with worker_session() as session:
            # The lock is held while working. If this process dies, it is released
            # and another worker can pick the job up.
            locked = session.scalars(
                select(Job)
                .where(Job.id == job_id, Job.status == "queued")
                .with_for_update(skip_locked=True)
            ).first()
            if locked is None:
                return True
            enter_organisation(session, organisation_id)
            handler(session, payload)
            session.execute(
                update(Job)
                .where(Job.id == job_id)
                .values(status="done", finished_at=func.now(), error=None)
            )
            session.commit()
    except Exception:
        log.exception("Job %s (%s) failed", job_id, kind)
        _fail(
            job_id,
            organisation_id,
            kind,
            payload,
            "Something went wrong on our side. Nothing was changed. Please try again.",
        )
    return True


def _fail(
    job_id: int, organisation_id: uuid.UUID, kind: str, payload: dict[str, Any], message: str
) -> None:
    _, on_failure = _handlers[kind]
    with worker_session(organisation_id) as session:
        on_failure(session, payload, message)
        session.execute(
            update(Job)
            .where(Job.id == job_id)
            .values(status="failed", finished_at=func.now(), error=message)
        )
        session.commit()


def run_all() -> int:
    count = 0
    while run_next():
        count += 1
    return count
