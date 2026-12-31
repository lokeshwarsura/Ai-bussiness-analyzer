"""Stores imports as versions, and undoes them.

Commit: retire the versions being replaced, then add the new ones as current.
Undo: retire this import's versions, then bring back the newest remaining
version of each. Both run in one transaction, one at a time per company.
"""

import uuid
from typing import Any

from psycopg import sql
from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.core.models import BUSINESS_TABLES, OrderLine, Upload, Versioned
from app.imports.validate import Records


class ImportConflict(ValueError):
    """The message is shown to the user."""


def lock_company(session: Session, organisation_id: uuid.UUID) -> None:
    session.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:id, 0))"),
        {"id": str(organisation_id)},
    )


def count_replaced(
    session: Session, organisation_id: uuid.UUID, model: type[Versioned], keys: list[str]
) -> int:
    return session.scalar(
        select(func.count()).where(
            model.organisation_id == organisation_id,
            model.is_current,
            model.natural_key == func.any(keys),
        )
    )


def check_line_identity(session: Session, organisation_id: uuid.UUID, records: Records) -> None:
    """An order stored by product and sent again by line number would count twice."""
    for numbered in (True, False):
        refs = {
            line["order_ref"]
            for line in records.get(OrderLine, [])
            if (line["line_number"] is not None) == numbered
        }
        if not refs:
            continue
        clash = session.scalars(
            select(OrderLine.order_ref)
            .where(
                OrderLine.organisation_id == organisation_id,
                OrderLine.is_current,
                OrderLine.order_ref == func.any(list(refs)),
                OrderLine.line_number.is_(None) if numbered else OrderLine.line_number.is_not(None),
            )
            .limit(1)
        ).first()
        if clash:
            before, now = ("without", "with") if numbered else ("with", "without")
            raise ImportConflict(
                f"Order {clash} was imported {before} line numbers, and this file is mapped {now} "
                "them, so its lines would count twice. Map the line number the same way as "
                "before, or undo the earlier import first."
            )


def _replace(
    session: Session, model: type[Versioned], upload: Upload, rows: list[dict[str, Any]]
) -> None:
    """Retires the versions these rows replace, then adds the rows as current.

    The rows go through a temporary table, because Postgres does not allow COPY
    into a table with row-level security. Both later steps obey those rules."""
    if not rows:
        return
    names = list(rows[0])
    table = sql.Identifier(model.__tablename__)
    staging = sql.Identifier(f"incoming_{model.__tablename__}")
    columns = sql.SQL(", ").join(map(sql.Identifier, names))
    session.flush()
    with session.connection().connection.driver_connection.cursor() as cursor:
        cursor.execute(
            sql.SQL("create temp table {} on commit drop as select {} from {} with no data").format(
                staging, columns, table
            )
        )
        with cursor.copy(sql.SQL("copy {} ({}) from stdin").format(staging, columns)) as copy:
            for row in rows:
                copy.write_row([row[name] for name in names])
        cursor.execute(sql.SQL("analyze {}").format(staging))
        cursor.execute(
            sql.SQL(
                "update {} set is_current = false where organisation_id = %s and is_current"
                " and natural_key in (select natural_key from {})"
            ).format(table, staging),
            (upload.organisation_id,),
        )
        cursor.execute(
            sql.SQL(
                "insert into {} (organisation_id, upload_id, is_current, {})"
                " select %s, %s, true, {} from {}"
            ).format(table, columns, columns, staging),
            (upload.organisation_id, upload.id),
        )
        cursor.execute(sql.SQL("drop table {}").format(staging))


def commit(session: Session, upload: Upload, records: Records) -> None:
    organisation_id = upload.organisation_id
    lock_company(session, organisation_id)
    check_line_identity(session, organisation_id, records)

    for model, rows in records.items():
        _replace(session, model, upload, rows)
    # Postgres would notice the new rows by itself within a minute. Until then it
    # plans for a company without data, and the first figures can take minutes.
    session.execute(text(f"analyze {', '.join(model.__tablename__ for model in records)}"))

    latest = session.scalar(
        select(func.max(Upload.version)).where(Upload.organisation_id == organisation_id)
    )
    upload.version = (latest or 0) + 1
    upload.status = "committed"
    upload.committed_at = func.now()


def undo(session: Session, upload: Upload) -> None:
    organisation_id = upload.organisation_id
    for model in BUSINESS_TABLES:
        retiring = select(model.natural_key).where(model.upload_id == upload.id, model.is_current)
        restored = session.scalars(
            select(model.id)
            .join(Upload, Upload.id == model.upload_id)
            .where(
                model.organisation_id == organisation_id,
                model.upload_id != upload.id,
                model.natural_key.in_(retiring),
                Upload.status == "committed",
            )
            .ext(distinct_on(model.natural_key))
            .order_by(model.natural_key, Upload.version.desc())
        ).all()
        session.execute(
            update(model)
            .where(model.upload_id == upload.id, model.is_current)
            .values(is_current=False)
            .execution_options(synchronize_session=False)
        )
        if restored:
            session.execute(
                update(model)
                .where(model.id == func.any(list(restored)))
                .values(is_current=True)
                .execution_options(synchronize_session=False)
            )
    upload.status = "undone"
    upload.undone_at = func.now()
