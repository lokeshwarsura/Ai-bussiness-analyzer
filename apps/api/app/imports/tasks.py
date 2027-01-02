"""The two background steps of an import: check the file, then store it."""

import uuid
from collections.abc import Callable, Iterable
from datetime import datetime
from decimal import Decimal, localcontext
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, insert, select
from sqlalchemy.orm import Session

from app.analytics import runs
from app.core import audit
from app.core.config import get_settings
from app.core.jobs import TOO_LARGE, register
from app.core.models import CustomerOrder, OrderLine, Organisation, Upload, UploadError, UploadFile
from app.core.numbers import plain
from app.imports import store
from app.imports.datasets import DATASETS, SALES, mapping_problems
from app.imports.doubts import Answers, find_misfits, find_warnings
from app.imports.reader import FileProblem, read_table
from app.imports.validate import EXACT, Checked, Options, check

CHECK = "check_upload"
COMMIT = "commit_upload"


def _run_check(session: Session, upload: Upload) -> Checked:
    settings = get_settings()
    organisation = session.get_one(Organisation, upload.organisation_id)
    dataset = DATASETS[upload.dataset]
    content = session.get_one(UploadFile, upload.id).content
    table = read_table(upload.filename, content, upload.sheet, upload.heading_row)
    answers = Answers(**upload.answers)
    problems = mapping_problems(
        dataset, table.headers, upload.mapping, upload.fixed_values, answers.row_is
    )
    if problems:
        raise FileProblem(" ".join(problems))
    timezone = ZoneInfo(organisation.timezone)
    checked = check(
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
            answers=answers,
            fixed=upload.fixed_values,
        ),
    )
    if table.doubt:
        checked.notes.insert(0, table.doubt)
    return checked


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
    dataset = DATASETS[upload.dataset].read_as(upload.answers.get("row_is"))
    warnings = find_warnings(dataset, checked.columns, upload.mapping, upload.currency)
    warnings += checked.notes
    if upload.dataset == SALES.key:
        warnings += find_misfits(checked.rows, upload.mapping)
        warnings += store.find_overlap(session, upload.organisation_id, checked.records)
        warnings += store.find_left_out(session, upload.organisation_id, checked.records)
    upload.preview = {"items": _preview(session, upload, checked), "warnings": warnings}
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
    return {"label": label, "value": str(value), "unit": unit}


def _sums(label: str, amounts: Iterable[tuple[str, Decimal]], own: str) -> list[dict[str, Any]]:
    """One total for each currency, the company's own first."""
    totals: dict[str, Decimal] = {}
    with localcontext(EXACT):
        for currency, amount in amounts:
            totals[currency] = totals.get(currency, Decimal(0)) + amount
    return [
        {
            "label": label if currency == own else f"{label} in {currency}",
            "value": plain(total),
            "unit": "money",
            "currency": currency,
        }
        for currency, total in sorted(totals.items(), key=lambda item: (item[0] != own, item[0]))
    ]


def _sales_preview(checked: Checked, own: str) -> list[dict[str, Any]]:
    orders = {order["order_ref"]: order for order in checked.records[CustomerOrder]}
    stored = checked.records[OrderLine]
    lines = [(orders[line["order_ref"]], line) for line in stored if line["counts"]]
    whole = any(line["quantity"] is None for line in stored)

    def sums(label: str, read: Callable[[dict[str, Any]], Decimal | None]) -> list[dict[str, Any]]:
        found = ((order["currency"], read(line)) for order, line in lines)
        return _sums(label, [item for item in found if item[1] is not None], own)

    def cost(line: dict[str, Any]) -> Decimal | None:
        if line["unit_cost"] is None:
            return line["total_cost"]
        with localcontext(EXACT):
            return line["quantity"] * line["unit_cost"]

    def sold(line: dict[str, Any]) -> bool:
        return line["amount"] >= 0 if line["quantity"] is None else line["quantity"] > 0

    items = [
        *sums("Revenue", lambda line: line["amount"]),
        *sums("Costs", cost),
        *sums("Discounts", lambda line: line["discount"] if sold(line) else None),
        _item("Orders", len({order["order_ref"] for order, _ in lines})),
    ]
    if whole:
        if credited := sum(line["amount"] < 0 for _, line in lines):
            items.append(_item("Orders with a negative amount", credited))
    else:
        items += [
            _item("Order lines", len(lines)),
            _item("Returned lines", sum(line["quantity"] < 0 for _, line in lines)),
        ]
    if len(lines) < len(stored):
        what = "Orders" if whole else "Order lines"
        items.append(_item(f"{what} that do not count", len(stored) - len(lines)))
    if lines:
        days = [order["order_date"] for order, _ in lines]
        items += [_item("First order", min(days), "date"), _item("Last order", max(days), "date")]
    return items


def _preview(session: Session, upload: Upload, checked: Checked) -> list[dict[str, Any]]:
    """Totals the user can compare with their own before confirming."""
    own = session.get_one(Organisation, upload.organisation_id).currency
    main_model, main_rows = list(checked.records.items())[-1]
    if upload.dataset == SALES.key and main_rows:
        items = _sales_preview(checked, own)
    else:
        items = [_item(DATASETS[upload.dataset].label, len(main_rows))]
        if upload.dataset == "marketing":
            items += _sums("Spend", [(row["currency"], row["spend"]) for row in main_rows], own)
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
    if message == TOO_LARGE:
        message += " Split it into smaller files."
    if upload and upload.status in ("checking", "committing"):
        upload.status, upload.failure = "failed", message


register(CHECK, check_upload, _mark_failed)
register(COMMIT, commit_upload, _mark_failed)
