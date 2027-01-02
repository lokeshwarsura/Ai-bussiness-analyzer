"""Stores imports as versions, and undoes them.

Commit: retire the versions being replaced, then add the new ones as current.
Undo: retire this import's versions, then bring back the newest remaining
version of each. Both run in one transaction, one at a time per company.
"""

import uuid
from typing import Any, Literal

from psycopg import sql
from sqlalchemy import case, func, select, text, update
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.core.models import BUSINESS_TABLES, OrderLine, Upload, Versioned
from app.imports.validate import Records


class ImportConflict(ValueError):
    """The message is shown to the user."""


CHANGING_DATA, ADDING_FILES = 0, 1


def lock_company(session: Session, organisation_id: uuid.UUID, doing: int = CHANGING_DATA) -> None:
    """Until the end of the transaction, nobody else does the same in this company."""
    session.execute(
        text("select pg_advisory_xact_lock(hashtextextended(:id, :doing))"),
        {"id": str(organisation_id), "doing": doing},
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


Stored = Literal["whole", "line", "product"]


def _stored_as(line: dict[str, Any]) -> Stored:
    if line["quantity"] is None:
        return "whole"
    return "product" if line["line_number"] is None else "line"


def _clash(order: str, before: Stored, now: Stored) -> str:
    if before == "whole":
        said = f"Order {order} was imported as one whole order, and this file lists its lines"
    elif now == "whole":
        said = f"Order {order} was imported line by line, and this file has it as one whole order"
    else:
        words = ("without", "with") if now == "line" else ("with", "without")
        return (
            f"Order {order} was imported {words[0]} line numbers, and this file is mapped "
            f"{words[1]} them, so its lines would count twice. Map the line number the same way "
            "as before, or undo the earlier import first."
        )
    return (
        f"{said}, so it would count twice. Undo the earlier import first, or take the order out "
        "of this file."
    )


def check_line_identity(session: Session, organisation_id: uuid.UUID, records: Records) -> None:
    """There are three ways to store an order: whole, by line number and by product.
    One that is stored in two of them would count twice."""
    orders: dict[Stored, set[str]] = {}
    for line in records.get(OrderLine, []):
        orders.setdefault(_stored_as(line), set()).add(line["order_ref"])
    kind = case(
        (OrderLine.quantity.is_(None), "whole"),
        (OrderLine.line_number.is_(None), "product"),
        else_="line",
    )
    for now, refs in orders.items():
        clash = session.execute(
            select(OrderLine.order_ref, kind)
            .where(
                OrderLine.organisation_id == organisation_id,
                OrderLine.is_current,
                OrderLine.order_ref == func.any(list(refs)),
                kind != now,
            )
            .limit(1)
        ).first()
        if clash:
            order, before = clash
            raise ImportConflict(_clash(order, before, now))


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
