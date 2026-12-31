"""Creates an upload from a file. Shared by the API and the demo company."""

import hashlib
import itertools
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Organisation, Upload, UploadFile
from app.imports.datasets import Dataset, suggest_mapping
from app.imports.reader import Table, read_table

SAMPLE_ROWS = 5


def sample_of(table: Table) -> list[list[str | None]]:
    return [
        [None if cell is None else str(cell)[:80] for cell in cells]
        for _, cells in itertools.islice(table.rows, SAMPLE_ROWS)
    ]


def create_upload(
    session: Session,
    organisation: Organisation,
    dataset: Dataset,
    filename: str,
    content: bytes,
    user_id: uuid.UUID | None,
) -> Upload:
    table = read_table(filename, content)
    upload = Upload(
        organisation_id=organisation.id,
        dataset=dataset.key,
        filename=filename,
        file_size=len(content),
        file_sha256=hashlib.sha256(content).hexdigest(),
        status="draft",
        sheets=table.sheets,
        sheet=table.sheet,
        columns=table.headers,
        sample=sample_of(table),
        mapping=suggest_mapping(dataset, table.headers),
        currency=organisation.currency,
        created_by=user_id,
    )
    session.add(upload)
    session.flush()
    session.add(UploadFile(upload_id=upload.id, organisation_id=organisation.id, content=content))
    session.flush()
    return upload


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
