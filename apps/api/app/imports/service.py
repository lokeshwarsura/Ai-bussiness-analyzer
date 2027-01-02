"""Creates an upload from a file. Shared by the API and the demo company."""

import hashlib
import uuid

from sqlalchemy import cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from app.core.models import Organisation, Upload, UploadFile
from app.imports.datasets import DATASETS, FIELDS_OF, new_fields
from app.imports.reader import open_book
from app.imports.recognise import Look, look

SAMPLE_ROWS = 5


def _show(upload: Upload, found: Look, currency: str) -> None:
    """Starts the choices of an upload afresh from what its file shows."""
    table = found.table
    upload.sheets, upload.sheet = table.sheets, table.sheet
    upload.columns, upload.heading_row = table.headers, table.heading_row
    upload.top_rows = [{"row": number, "text": text} for number, text in table.top_rows]
    upload.sample = [
        [None if cell is None else str(cell)[:80] for cell in cells]
        for _, cells in found.rows[:SAMPLE_ROWS]
    ]
    upload.dataset, upload.mapping = found.dataset, found.mapping
    upload.recognised = {
        "guesses": [
            {"dataset": guess.dataset, "missing": guess.missing, "fits": guess.fits}
            for guess in found.guesses
        ],
        "unclear": found.unclear,
        "fields_of": FIELDS_OF,
    }
    upload.date_format = upload.decimal_mark = upload.tax = None
    upload.answers, upload.fixed_values, upload.questions = {}, {}, []
    upload.currency = currency
    upload.status = "draft"


def last_layout(session: Session, upload: Upload, kind: str | None) -> Upload | None:
    """The newest import of this company with exactly the same columns. When there
    are several types of them, the one that fits the file best."""
    query = select(Upload).where(
        Upload.organisation_id == upload.organisation_id,
        Upload.status == "committed",
        Upload.columns == cast(upload.columns, JSONB),
    )
    if kind:
        query = query.where(Upload.dataset == kind)
    query = query.distinct(Upload.dataset).order_by(Upload.dataset, Upload.version.desc())
    best_first = [guess["dataset"] for guess in upload.recognised["guesses"]]
    found = session.scalars(query).all()
    return min(found, key=lambda earlier: best_first.index(earlier.dataset), default=None)


def _start(session: Session, upload: Upload, found: Look, kind: str | None, currency: str) -> None:
    """`kind` is the type that a person chose."""
    _show(upload, found, currency)
    earlier = last_layout(session, upload, kind)
    if earlier:
        _start_from(upload, earlier)
    if kind or earlier:
        upload.recognised = upload.recognised | {"chosen": True}


def _start_from(upload: Upload, earlier: Upload) -> None:
    for name in (
        *("dataset", "mapping", "currency", "date_format", "decimal_mark"),
        *("answers", "tax", "fixed_values"),
    ):
        setattr(upload, name, getattr(earlier, name))
    more = fields_since(upload, earlier)
    upload.mapping = earlier.mapping | more
    upload.recognised = upload.recognised | {
        "unclear": {},
        "started_from": {
            "id": str(earlier.id),
            "filename": earlier.filename,
            "committed_at": earlier.committed_at.isoformat(),
            "new_fields": [DATASETS[upload.dataset].field(key).label for key in more],
        },
    }


def fields_since(upload: Upload, earlier: Upload) -> dict[str, str]:
    """What the columns of an earlier import can give now and could not give then."""
    fields_of = earlier.recognised.get("fields_of", 1)
    if fields_of >= FIELDS_OF:
        return {}
    used = earlier.mapping | dict.fromkeys(earlier.fixed_values, "")
    return new_fields(DATASETS[earlier.dataset], upload.columns, upload.sample, used, fields_of)


def now_readable(session: Session, upload: Upload) -> dict[str, str]:
    """The same for an import that counts, unless a later one has these columns too."""
    if upload.status != "committed":
        return {}
    found = fields_since(upload, upload)
    if not found or session.scalar(
        select(func.count()).where(
            Upload.organisation_id == upload.organisation_id,
            Upload.status == "committed",
            Upload.dataset == upload.dataset,
            Upload.version > upload.version,
            Upload.columns == cast(upload.columns, JSONB),
        )
    ):
        return {}
    return found


def create_upload(
    session: Session,
    organisation: Organisation,
    kind: str | None,
    filename: str,
    content: bytes,
    user_id: uuid.UUID | None,
) -> Upload:
    upload = Upload(
        organisation_id=organisation.id,
        filename=filename,
        file_size=len(content),
        file_sha256=hashlib.sha256(content).hexdigest(),
        currency=organisation.currency,
        created_by=user_id,
    )
    _start(session, upload, look(open_book(filename, content), kind), kind, organisation.currency)
    session.add(upload)
    session.flush()
    session.add(UploadFile(upload_id=upload.id, organisation_id=organisation.id, content=content))
    session.flush()
    return upload


def change_layout(
    session: Session,
    organisation: Organisation,
    upload: Upload,
    content: bytes,
    dataset: str | None = None,
    sheet: str | None = None,
    heading_row: int | None = None,
) -> None:
    """Another type, sheet or heading row. The columns are matched again."""
    if dataset and not sheet and not heading_row:
        heading_row = upload.heading_row
    # A type that a person chose stays until they choose another one.
    kind = dataset or (upload.dataset if upload.recognised.get("chosen") else None)
    book = open_book(upload.filename, content)
    found = look(book, kind, sheet or upload.sheet, heading_row)
    if found.dataset is None and upload.dataset:
        found = look(book, upload.dataset, sheet or upload.sheet, heading_row)
    _start(session, upload, found, kind, organisation.currency)


def same_file_imported(session: Session, upload: Upload) -> bool:
    return bool(
        session.scalar(
            select(func.count()).where(
                Upload.organisation_id == upload.organisation_id,
                Upload.file_sha256 == upload.file_sha256,
                Upload.dataset == upload.dataset,
                Upload.status == "committed",
                Upload.id != upload.id,
            )
        )
    )
