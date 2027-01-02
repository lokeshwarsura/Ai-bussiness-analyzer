"""Everything a company has stored, as a ZIP of CSV files."""

import csv
import io
import uuid
import zipfile
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import BUSINESS_TABLES, Upload
from app.core.numbers import plain

_HIDDEN = {"id", "organisation_id", "natural_key", "is_current"}
_UPLOAD_COLUMNS = (
    "id",
    "version",
    "dataset",
    "filename",
    "status",
    "currency",
    "tax",
    "row_count",
    "valid_count",
    "rejected_count",
    "created_at",
    "committed_at",
    "undone_at",
)


def safe_cell(value: Any) -> str:
    """Text that starts like a formula gets a quote mark, so opening the export
    in a spreadsheet cannot run it. Numbers are left alone."""
    if value is None:
        return ""
    if isinstance(value, Decimal):
        return plain(value)
    if isinstance(value, bool | int | date | datetime | uuid.UUID):
        return str(value)
    text = str(value)
    return f"'{text}" if text[:1] in ("=", "+", "-", "@", "\t", "\r", "\n") else text


def _csv(headers: list[str], rows: Any) -> str:
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(headers)
    for row in rows:
        writer.writerow([safe_cell(value) for value in row])
    return "\ufeff" + buffer.getvalue()


def export_zip(session: Session, organisation_id: uuid.UUID) -> bytes:
    archive_bytes = io.BytesIO()
    with zipfile.ZipFile(archive_bytes, "w", zipfile.ZIP_DEFLATED) as archive:
        uploads = select(*(getattr(Upload, name) for name in _UPLOAD_COLUMNS)).where(
            Upload.organisation_id == organisation_id
        )
        archive.writestr("uploads.csv", _csv(list(_UPLOAD_COLUMNS), session.execute(uploads)))
        for model in BUSINESS_TABLES:
            columns = [column for column in model.__table__.columns if column.name not in _HIDDEN]
            rows = session.execute(
                select(*columns)
                .where(model.organisation_id == organisation_id, model.is_current)
                .order_by(model.id)
            )
            archive.writestr(
                f"{model.__tablename__}.csv", _csv([column.name for column in columns], rows)
            )
    return archive_bytes.getvalue()
