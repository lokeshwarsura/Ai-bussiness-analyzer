"""Fills a demo company. Its files go through the same import as real ones."""

from datetime import datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from demo.generator import generate
from sqlalchemy.orm import Session

from app.core.jobs import register
from app.core.models import Organisation, Upload
from app.imports import tasks
from app.imports.datasets import DATASETS
from app.imports.service import create_upload

SEED = "seed_demo"

COMPANY = {
    "name": "Harbour & Pine (demo)",
    "currency": "INR",
    "timezone": "Asia/Kolkata",
    "financial_year_start_month": 4,
}


def seed_demo(session: Session, payload: dict[str, Any]) -> None:
    organisation_id = session.info["organisation_id"]
    organisation = session.get_one(Organisation, organisation_id)
    if not organisation.is_demo:
        raise RuntimeError("Demo data can only go into a demo company.")
    today = datetime.now(ZoneInfo(organisation.timezone)).date()
    for dataset, filename, content in generate(end=today - timedelta(days=1)):
        upload = create_upload(session, organisation, DATASETS[dataset], filename, content, None)
        _run(session, upload, "checking", tasks.check_upload, "ready")
        _run(session, upload, "committing", tasks.commit_upload, "committed")


def _run(session: Session, upload: Upload, start: str, step: Any, expected: str) -> None:
    upload.status = start
    session.flush()
    step(session, {"upload_id": str(upload.id)})
    if upload.status != expected:
        raise RuntimeError(f"{upload.filename} is {upload.status}: {upload.failure}")


def _on_failure(session: Session, payload: dict[str, Any], message: str) -> None:
    """Everything ran in one transaction, so the company is simply still empty."""


register(SEED, seed_demo, _on_failure)
