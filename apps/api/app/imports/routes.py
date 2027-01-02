"""The import flow: upload, map, check, confirm, undo."""

import csv
import io
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Response, UploadFile
from pydantic import BaseModel, StringConstraints
from sqlalchemy import case, delete, func, select
from sqlalchemy import text as sql_text
from sqlalchemy.orm import Session

from app.analytics import runs
from app.auth.identity import signed_in
from app.core import audit
from app.core.config import get_settings
from app.core.jobs import enqueue
from app.core.models import (
    Customer,
    CustomerOrder,
    MarketingSpend,
    OrderLine,
    Product,
    Review,
    Subscription,
    Upload,
    UploadError,
)
from app.core.models import UploadFile as StoredFile
from app.imports import store, tasks
from app.imports.datasets import DATASETS, mapping_problems, suggest_mapping
from app.imports.doubts import Answers
from app.imports.reader import FileProblem, read_table
from app.imports.service import create_upload, same_file_imported, sample_of
from app.organisations.context import Analyst, OrgContext, Viewer

router = APIRouter(tags=["imports"])

Status = Literal[
    "draft", "checking", "needs_answer", "ready", "committing", "committed", "failed", "undone"
]
EDITABLE = ("draft", "needs_answer", "ready", "failed")
Tax = Literal["included", "excluded", "unknown"]


class FieldOut(BaseModel):
    key: str
    label: str
    required: bool
    help: str
    money: bool


class DatasetOut(BaseModel):
    key: str
    label: str
    description: str
    unlocks: list[str]
    fields: list[FieldOut]
    one_of: list[list[str]]
    uses_currency: bool


class Answer(BaseModel):
    value: str
    label: str


class Question(BaseModel):
    field: Literal[
        "date_format",
        "decimal_mark",
        "statuses",
        "amount_is",
        "price_is",
        "discount_is",
        "cost_is",
    ]
    prompt: str
    options: list[Answer]
    # When the same choice is made for several things, such as each order status.
    items: list[Answer] = []


class PreviewItem(BaseModel):
    label: str
    value: str
    unit: Literal["count", "money", "date"]
    currency: str | None = None


class UploadOut(BaseModel):
    id: uuid.UUID
    dataset: str
    filename: str
    file_size: int
    status: Status
    version: int | None
    currency: str
    row_count: int | None
    valid_count: int | None
    rejected_count: int | None
    failure: str | None
    created_at: datetime
    committed_at: datetime | None
    undone_at: datetime | None


class UploadDetail(UploadOut):
    sheets: list[str]
    sheet: str | None
    columns: list[str]
    sample: list[list[str | None]]
    mapping: dict[str, str]
    date_format: str | None
    decimal_mark: str | None
    answers: Answers
    tax: Tax | None
    questions: list[Question]
    preview: list[PreviewItem]
    warnings: list[str]
    already_imported: bool


class CheckIn(BaseModel):
    mapping: dict[str, str]
    sheet: str | None = None
    currency: Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$")]
    date_format: Literal["dmy", "mdy"] | None = None
    decimal_mark: Literal[".", ","] | None = None
    answers: Answers = Answers()
    # Whether the amounts include tax. The app compares files, it adds no tax.
    tax: Tax | None = None


class SheetIn(BaseModel):
    sheet: str


class CommitIn(BaseModel):
    skip_rejected: bool = False


class RowErrorOut(BaseModel):
    row_number: int
    column_name: str | None
    value: str | None
    reason: str


class RowErrors(BaseModel):
    total_rows: int
    stored: int
    items: list[RowErrorOut]


class FieldCompleteness(BaseModel):
    label: str
    filled: int
    total: int


class DatasetCompleteness(BaseModel):
    key: str
    label: str
    unlocks: list[str]
    records: int
    first_date: date | None
    last_date: date | None
    fields: list[FieldCompleteness]


@router.get("/datasets", dependencies=[Depends(signed_in)])
def list_datasets() -> list[DatasetOut]:
    return [
        DatasetOut(
            key=item.key,
            label=item.label,
            description=item.description,
            unlocks=list(item.unlocks),
            fields=[
                FieldOut(
                    key=f.key,
                    label=f.label,
                    required=f.required,
                    help=f.help,
                    money=f.kind == "money",
                )
                for f in item.fields
            ],
            one_of=[list(group) for group in item.one_of],
            uses_currency=any(f.kind == "money" for f in item.fields),
        )
        for item in DATASETS.values()
    ]


@router.get(
    "/datasets/{dataset}/template",
    dependencies=[Depends(signed_in)],
    response_class=Response,
)
def download_template(dataset: str) -> Response:
    """Headings only. A sample row could end up imported as real data."""
    if dataset not in DATASETS:
        raise HTTPException(404, "There is no such upload type.")
    buffer = io.StringIO(newline="")
    csv.writer(buffer).writerow([item.label for item in DATASETS[dataset].fields])
    return Response(
        "\ufeff" + buffer.getvalue(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{dataset}-template.csv"'},
    )


def _out(upload: Upload) -> UploadOut:
    return UploadOut.model_validate(upload, from_attributes=True)


def _detail(db: Session, upload: Upload) -> UploadDetail:
    return UploadDetail(
        **_out(upload).model_dump(),
        sheets=upload.sheets,
        sheet=upload.sheet,
        columns=upload.columns,
        sample=upload.sample,
        mapping=upload.mapping,
        date_format=upload.date_format,
        decimal_mark=upload.decimal_mark,
        answers=Answers(**upload.answers),
        tax=upload.tax,
        questions=upload.questions,
        preview=(upload.preview or {}).get("items", []),
        warnings=(upload.preview or {}).get("warnings", []),
        already_imported=same_file_imported(db, upload),
    )


def _find(context: OrgContext, upload_id: uuid.UUID, *, lock: bool = False) -> Upload:
    query = select(Upload).where(
        Upload.id == upload_id, Upload.organisation_id == context.organisation.id
    )
    if lock:
        query = query.with_for_update()
    upload = context.db.scalars(query).first()
    if upload is None:
        raise HTTPException(404, "There is no such upload.")
    return upload


@router.get("/organisations/{organisation_id}/uploads")
def list_uploads(context: Viewer) -> list[UploadOut]:
    uploads = context.db.scalars(
        select(Upload)
        .where(Upload.organisation_id == context.organisation.id)
        .order_by(Upload.created_at.desc())
        .limit(200)
    )
    return [_out(upload) for upload in uploads]


@router.post("/organisations/{organisation_id}/uploads", status_code=201)
def upload_file(
    context: Analyst, dataset: Annotated[str, Form()], file: UploadFile
) -> UploadDetail:
    settings = get_settings()
    if dataset not in DATASETS:
        raise HTTPException(422, "Choose what this file contains.")
    recent = context.db.scalar(
        select(func.count())
        .select_from(Upload)
        .where(
            Upload.organisation_id == context.organisation.id,
            Upload.created_at > datetime.now(UTC) - timedelta(hours=1),
        )
    )
    if recent >= settings.max_uploads_per_hour:
        raise HTTPException(429, "That is a lot of uploads in one hour. Try again later.")
    content = file.file.read(settings.max_upload_bytes + 1)
    if len(content) > settings.max_upload_bytes:
        limit = settings.max_upload_bytes // (1024 * 1024)
        raise HTTPException(413, f"This file is larger than {limit} MB. Split it into parts.")
    filename = (file.filename or "upload").replace("\\", "/").split("/")[-1][:200]
    try:
        upload = create_upload(
            context.db, context.organisation, DATASETS[dataset], filename, content, context.user_id
        )
    except FileProblem as problem:
        raise HTTPException(422, str(problem)) from None
    context.db.commit()
    return _detail(context.db, upload)


@router.get("/organisations/{organisation_id}/uploads/{upload_id}")
def read_upload(upload_id: uuid.UUID, context: Viewer) -> UploadDetail:
    return _detail(context.db, _find(context, upload_id))


@router.post("/organisations/{organisation_id}/uploads/{upload_id}/sheet")
def choose_sheet(upload_id: uuid.UUID, body: SheetIn, context: Analyst) -> UploadDetail:
    db = context.db
    upload = _find(context, upload_id, lock=True)
    if upload.status not in EDITABLE:
        raise HTTPException(409, "This upload can no longer be changed.")
    content = db.get_one(StoredFile, upload.id).content
    try:
        table = read_table(upload.filename, content, body.sheet)
    except FileProblem as problem:
        raise HTTPException(422, str(problem)) from None
    upload.sheet, upload.columns, upload.sample = table.sheet, table.headers, sample_of(table)
    upload.mapping = suggest_mapping(DATASETS[upload.dataset], table.headers)
    upload.date_format = upload.decimal_mark = None
    upload.answers = {}
    upload.status = "draft"
    db.commit()
    return _detail(db, upload)


@router.post("/organisations/{organisation_id}/uploads/{upload_id}/check")
def check_file(upload_id: uuid.UUID, body: CheckIn, context: Analyst) -> UploadDetail:
    db = context.db
    upload = _find(context, upload_id, lock=True)
    if upload.status not in EDITABLE:
        raise HTTPException(409, "This upload can no longer be changed.")
    if body.sheet and body.sheet != upload.sheet:
        raise HTTPException(409, "Choose the sheet first.")
    problems = mapping_problems(DATASETS[upload.dataset], upload.columns, body.mapping)
    if problems:
        raise HTTPException(422, " ".join(problems))
    upload.mapping = body.mapping
    upload.currency = body.currency
    upload.date_format = body.date_format
    upload.decimal_mark = body.decimal_mark
    upload.answers = body.answers.model_dump(exclude_none=True)
    upload.tax = body.tax
    upload.status = "checking"
    enqueue(db, context.organisation.id, tasks.CHECK, upload_id=str(upload.id))
    db.commit()
    return _detail(db, upload)


@router.post("/organisations/{organisation_id}/uploads/{upload_id}/commit")
def commit_file(upload_id: uuid.UUID, body: CommitIn, context: Analyst) -> UploadDetail:
    db = context.db
    upload = _find(context, upload_id, lock=True)
    if upload.status != "ready":
        raise HTTPException(409, "Check the file before importing it.")
    if not upload.valid_count:
        raise HTTPException(422, "No row in this file can be imported.")
    if upload.rejected_count and not body.skip_rejected:
        raise HTTPException(
            409, f"{upload.rejected_count:,} rows have problems. Confirm that they can be skipped."
        )
    upload.status = "committing"
    enqueue(
        db,
        context.organisation.id,
        tasks.COMMIT,
        upload_id=str(upload.id),
        user_id=str(context.user_id),
    )
    db.commit()
    return _detail(db, upload)


@router.post("/organisations/{organisation_id}/uploads/{upload_id}/undo")
def undo_import(upload_id: uuid.UUID, context: Analyst) -> UploadDetail:
    db = context.db
    store.lock_company(db, context.organisation.id)
    upload = _find(context, upload_id, lock=True)
    if upload.status != "committed":
        raise HTTPException(409, "Only a finished import can be undone.")
    db.execute(sql_text("set local statement_timeout = '60s'"))
    store.undo(db, upload)
    audit.record(
        db,
        "import_undone",
        organisation_id=context.organisation.id,
        user_id=context.user_id,
        upload_id=str(upload.id),
        filename=upload.filename,
    )
    db.flush()
    runs.refresh(db, context.organisation.id)
    db.commit()
    db.refresh(upload)
    return _detail(db, upload)


@router.delete("/organisations/{organisation_id}/uploads/{upload_id}", status_code=204)
def discard_upload(upload_id: uuid.UUID, context: Analyst) -> None:
    upload = _find(context, upload_id, lock=True)
    if upload.status not in EDITABLE:
        raise HTTPException(409, "Undo this import instead. Its history is kept.")
    context.db.execute(delete(Upload).where(Upload.id == upload.id))
    context.db.commit()


@router.get("/organisations/{organisation_id}/uploads/{upload_id}/errors")
def list_errors(
    upload_id: uuid.UUID, context: Viewer, limit: Annotated[int, Query(ge=1, le=1000)] = 100
) -> RowErrors:
    upload = _find(context, upload_id)
    where = UploadError.upload_id == upload.id
    stored = context.db.scalar(select(func.count()).select_from(UploadError).where(where))
    items = context.db.scalars(
        select(UploadError)
        .where(where)
        .order_by(UploadError.row_number, UploadError.id)
        .limit(limit)
    )
    return RowErrors(
        total_rows=upload.rejected_count or 0,
        stored=stored,
        items=[RowErrorOut.model_validate(item, from_attributes=True) for item in items],
    )


# What the completeness screen counts: table, its date column, optional fields.
_COMPLETENESS: dict[str, tuple[Any, Any, list[tuple[str, Any]]]] = {
    "customers": (
        Customer,
        Customer.signup_date,
        [
            ("Sign-up date", Customer.signup_date),
            ("Region", Customer.region),
            ("Segment", Customer.segment),
        ],
    ),
    "products": (
        Product,
        None,
        [("Category", Product.category), ("Unit cost", Product.unit_cost)],
    ),
    "subscriptions": (
        Subscription,
        Subscription.start_date,
        [
            ("End date", Subscription.end_date),
            ("Plan", Subscription.plan),
            ("Price", Subscription.price),
        ],
    ),
    "marketing": (
        MarketingSpend,
        MarketingSpend.spend_date,
        [
            ("Campaign", MarketingSpend.campaign),
            ("Clicks", MarketingSpend.clicks),
            ("Attributed revenue", MarketingSpend.attributed_revenue),
        ],
    ),
    "reviews": (
        Review,
        Review.review_date,
        [("Rating", Review.rating), ("Date", Review.review_date)],
    ),
}


def _count(db: Session, source: Any, where: list[Any], day: Any, fields: list[tuple[str, Any]]):
    row = db.execute(
        select(
            func.count(),
            func.min(day) if day is not None else sql_text("null::date"),
            func.max(day) if day is not None else sql_text("null::date"),
            *(func.count(case((column.is_not(None), 1))) for _, column in fields),
        )
        .select_from(source)
        .where(*where)
    ).one()
    total, first, last, *filled = row
    return (
        total,
        first,
        last,
        [
            FieldCompleteness(label=label, filled=count, total=total)
            for (label, _), count in zip(fields, filled, strict=True)
        ],
    )


@router.get("/organisations/{organisation_id}/completeness")
def completeness(context: Viewer) -> list[DatasetCompleteness]:
    db, organisation_id = context.db, context.organisation.id
    result = []
    for dataset in DATASETS.values():
        if dataset.key == "sales":
            total, first, last, order_fields = _count(
                db,
                CustomerOrder,
                [CustomerOrder.organisation_id == organisation_id, CustomerOrder.is_current],
                CustomerOrder.order_date,
                [
                    ("Customer ID (orders)", CustomerOrder.customer_ref),
                    ("Region (orders)", CustomerOrder.region),
                    ("Channel (orders)", CustomerOrder.channel),
                    ("Campaign (orders)", CustomerOrder.campaign),
                ],
            )
            total, _, _, line_fields = _count(
                db,
                OrderLine,
                [OrderLine.organisation_id == organisation_id, OrderLine.is_current],
                None,
                [
                    ("Product ID (lines)", OrderLine.product_ref),
                    ("Cost (lines)", func.coalesce(OrderLine.unit_cost, OrderLine.total_cost)),
                ],
            )
            fields = order_fields + line_fields
        else:
            model, day, columns = _COMPLETENESS[dataset.key]
            total, first, last, fields = _count(
                db,
                model,
                [model.organisation_id == organisation_id, model.is_current],
                day,
                columns,
            )
        result.append(
            DatasetCompleteness(
                key=dataset.key,
                label=dataset.label,
                unlocks=list(dataset.unlocks),
                records=total,
                first_date=first,
                last_date=last,
                fields=fields,
            )
        )
    return result
