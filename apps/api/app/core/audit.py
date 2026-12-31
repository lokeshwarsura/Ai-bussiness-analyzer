"""Records who did what. The app role can add and read entries, never change them."""

import uuid
from typing import Any

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.models import AuditLog


def record(
    session: Session,
    action: str,
    *,
    organisation_id: uuid.UUID | None = None,
    user_id: uuid.UUID | None = None,
    **detail: Any,
) -> None:
    session.execute(
        insert(AuditLog)
        .values(organisation_id=organisation_id, user_id=user_id, action=action, detail=detail)
        .inline()
    )


def record_sign_in(session: Session, user_id: uuid.UUID, sign_in_session: str) -> None:
    """One entry per sign-in, however many requests that sign-in makes."""
    session.execute(
        insert(AuditLog)
        .values(user_id=user_id, action="sign_in", detail={}, sign_in_session=sign_in_session)
        .on_conflict_do_nothing()
        .inline()
    )
