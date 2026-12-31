"""Database sessions.

Every transaction tells Postgres who is asking and for which company. The
row-level security policies read those values, so a query that forgets its
company filter returns nothing instead of another company's rows.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session

from app.core.config import get_settings


@lru_cache
def app_engine() -> Engine:
    return create_engine(
        get_settings().database_url,
        pool_pre_ping=True,
        pool_size=get_settings().database_connections,
        max_overflow=get_settings().database_connections,
        hide_parameters=True,  # customer data must not reach the logs through errors
    )


@lru_cache
def worker_engine() -> Engine:
    return create_engine(
        get_settings().worker_database_url,
        pool_pre_ping=True,
        # The main lane, the sign of life, and each question answered at the same time.
        pool_size=2 + get_settings().questions_at_once,
        hide_parameters=True,
    )


def _apply_context(session: Session, _transaction, connection) -> None:
    info = session.info
    connection.execute(
        text(
            "select set_config('app.user_id', :user_id, true),"
            " set_config('app.user_email', :email, true),"
            " set_config('app.organisation_id', :organisation_id, true),"
            " set_config('statement_timeout', :patience, true)"
        ),
        {
            "user_id": str(info.get("user_id") or ""),
            "email": info.get("email") or "",
            "organisation_id": str(info.get("organisation_id") or ""),
            "patience": f"{info['patience']}s",
        },
    )


def new_session(
    engine: Engine,
    *,
    user_id: uuid.UUID | None = None,
    email: str | None = None,
    organisation_id: uuid.UUID | None = None,
) -> Session:
    session = Session(engine, expire_on_commit=False)
    settings = get_settings()
    waited_for = engine is app_engine()
    session.info.update(
        user_id=user_id,
        email=email,
        organisation_id=organisation_id,
        patience=settings.query_seconds if waited_for else settings.worker_query_seconds,
    )
    event.listen(session, "after_begin", _apply_context)
    return session


def enter_organisation(session: Session, organisation_id: uuid.UUID) -> None:
    """Switch the company for this and later transactions of the session."""
    session.info["organisation_id"] = organisation_id
    session.execute(
        text("select set_config('app.organisation_id', :id, true)"), {"id": str(organisation_id)}
    )


@contextmanager
def worker_session(organisation_id: uuid.UUID | None = None) -> Iterator[Session]:
    session = new_session(worker_engine(), organisation_id=organisation_id)
    try:
        yield session
    finally:
        session.close()
