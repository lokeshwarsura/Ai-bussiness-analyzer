"""The two background steps of an import: check the file, then store it."""

import uuid
from datetime import datetime
from decimal import Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.analytics import runs
from app.core import audit
from app.core.config import get_settings
from app.core.jobs import register
from app.core.models import CustomerOrder, OrderLine, Organisation, Upload, UploadError, UploadFile
from app.core.numbers import plain
from app.imports import store
from app.imports.datasets import DATASETS, SALES, mapping_problems
from app.imports.reader import FileProblem, read_table
from app.imports.validate import Checked, Options, check

CHECK = "check_upload"
COMMIT = "commit_upload"


def _run_check(session: Session, upload: Upload) -> Checked:
    settings = get_settings()
    organisation = session.get_one(Organisation, upload.organisation_id)
    dataset = DATASETS[upload.dataset]
    content = session.get_one(UploadFile, upload.id).content
    table = read_table(upload.filename, content, upload.sheet)
    problems = mapping_problems(dataset, table.headers, upload.mapping)
    if problems:
        raise FileProblem(" ".join(problems))
    timezone = ZoneInfo(organisation.timezone)
    return check(
        dataset,
        table,
        Options(
            mapping=upload.mapping,
            currency=upload.currency,
            timezone=timezone,
            today=datetime.now(timezone).date(),
            date_format=upload.date_format,
            decimal_mark=upload.decimal_mark,
            max_rows=settings.max_upload_rows,
        ),
    )


def check_upload(session: Session, payload: dict[str, Any]) -> None:
    upload = session.get_one(Upload, uuid.UUID(payload["upload_id"]))
    if upload.status != "checking":
        return
    session.execute(delete(UploadError).where(UploadError.upload_id == upload.id))
    upload.questions, upload.preview, upload.failure = [], None, None
    upload.row_count = upload.valid_count = upload.rejected_count = None
    try:
        checked = _run_check(session, upload)
        if checked.questions:
            upload.questions = checked.questions
            upload.status = "needs_answer"
            return
        store.check_line_identity(session, upload.organisation_id, checked.records)
    except (FileProblem, store.ImportConflict) as problem:
        upload.status, upload.failure = "failed", str(problem)
        return

    upload.row_count = checked.row_count
    upload.valid_count = len(checked.rows)
    upload.rejected_count = checked.rejected_count
    upload.preview = {"items": _preview(session, upload, checked)}
    upload.status = "ready"
    kept = checked.errors[: get_settings().max_stored_errors]
    if kept:
        session.execute(
            insert(UploadError),
            [
                {
                    "organisation_id": upload.organisation_id,
                    "upload_id": upload.id,
                    "row_number": error.row_number,
                    "column_name": error.column,
                    "value": error.value,
                    "reason": error.reason,
                }
                for error in kept
            ],
        )


def _item(label: str, value: Any, unit: str = "count") -> dict[str, Any]:
    if isinstance(value, Decimal):
        value = plain(value)
    return {"label": label, "value": str(value), "unit": unit}


def _preview(session: Session, upload: Upload, checked: Checked) -> list[dict[str, Any]]:
    """Totals the user can compare with their own before confirming."""
    items: list[dict[str, Any]] = []
    main_model, main_rows = list(checked.records.items())[-1]
    if upload.dataset == SALES.key and main_rows:
        orders = checked.records[CustomerOrder]
        lines = checked.records[OrderLine]
        days = [order["order_date"] for order in orders]
        items += [
            _item("Revenue", sum((line["amount"] for line in lines), Decimal(0)), "money"),
            _item("Orders", len(orders)),
            _item("Order lines", len(lines)),
            _item("Returned lines", sum(line["quantity"] < 0 for line in lines)),
            _item("First order", min(days), "date"),
            _item("Last order", max(days), "date"),
        ]
    else:
        items.append(_item(DATASETS[upload.dataset].label, len(main_rows)))
        if upload.dataset == "marketing":
            spend = sum((row["spend"] for row in main_rows), Decimal(0))
            items.append(_item("Spend", spend, "money"))
    keys = [row["natural_key"] for row in main_rows]
    replaced = store.count_replaced(session, upload.organisation_id, main_model, keys)
    items += [_item("New rows", len(keys) - replaced), _item("Replacing earlier rows", replaced)]
    return items


def commit_upload(session: Session, payload: dict[str, Any]) -> None:
    upload = session.get_one(Upload, uuid.UUID(payload["upload_id"]))
    if upload.status != "committing":
        return
    try:
        checked = _run_check(session, upload)
        if checked.questions or len(checked.rows) != upload.valid_count:
            raise FileProblem("The result changed since you checked it. Check the file again.")
        with session.begin_nested():
            store.commit(session, upload, checked.records)
    except (FileProblem, store.ImportConflict) as problem:
        session.refresh(upload)
        upload.status, upload.failure = "failed", str(problem)
        return
    audit.record(
        session,
        "import_committed",
        organisation_id=upload.organisation_id,
        user_id=uuid.UUID(payload["user_id"]) if payload.get("user_id") else None,
        upload_id=str(upload.id),
        filename=upload.filename,
        rows=upload.valid_count,
        rejected=upload.rejected_count,
    )
    runs.refresh(session, upload.organisation_id)


def _mark_failed(session: Session, payload: dict[str, Any], message: str) -> None:
    upload = session.scalars(
        select(Upload).where(Upload.id == uuid.UUID(payload["upload_id"]))
    ).first()
    if upload and upload.status in ("checking", "committing"):
        upload.status, upload.failure = "failed", message


register(CHECK, check_upload, _mark_failed)
register(COMMIT, commit_upload, _mark_failed)
