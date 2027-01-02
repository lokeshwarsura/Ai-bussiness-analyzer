"""Makes a report in the worker: gathers the figures once, writes both files."""

import time
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.analytics import runs
from app.core.jobs import enqueue, register
from app.core.models import Organisation, Report, ReportFile, Upload
from app.insights.dates import SharedDates, shared_dates
from app.organisations.context import OrgContext, Role

MAKE = "make_report"

LOOKS = 60
"""How often a report looks whether the analyses of the latest import are done."""


def committed_uploads(session: Session, organisation_id: uuid.UUID) -> list[str]:
    """The imports that figures come from now."""
    found = session.scalars(
        select(Upload.id)
        .where(Upload.organisation_id == organisation_id, Upload.status == "committed")
        .order_by(Upload.version)
    )
    return [str(upload_id) for upload_id in found]


def ask(session: Session, report: Report) -> None:
    session.add(report)
    enqueue(session, report.organisation_id, MAKE, report_id=str(report.id))


def sections_of(chosen: SharedDates, now: datetime) -> Any:
    from app.reports.sections import build

    return build(chosen, now)


def _files(document: Any) -> dict[str, bytes]:
    # Imported here, so the web process never loads these libraries.
    from app.reports import pdf, workbook

    return {"pdf": pdf.write(document), "xlsx": workbook.write(document)}


def _analysing(session: Session, organisation_id: uuid.UUID) -> bool:
    return any(
        runs.latest(session, organisation_id, kind)[0] == "waiting" for kind in runs.ANALYSES
    )


def make_report(session: Session, payload: dict[str, Any]) -> None:
    report = session.get(Report, uuid.UUID(payload["report_id"]))
    if report is None or report.status != "waiting":
        return
    organisation = session.get_one(Organisation, report.organisation_id)
    looks = payload.get("looks", 0)

    def go_behind() -> None:
        """An import or undo queues its analyses when it is done. The report goes
        behind them, so that it has their results."""
        if looks:
            time.sleep(1)
        enqueue(session, organisation.id, MAKE, report_id=str(report.id), looks=looks + 1)

    if looks < LOOKS and _analysing(session, organisation.id):
        return go_behind()

    context = OrgContext(session, report.created_by or uuid.UUID(int=0), organisation, Role.viewer)
    used = committed_uploads(session, organisation.id)
    if report.start_date and report.end_date:
        chosen = shared_dates(context, "custom", report.start_date, report.end_date)
    else:
        chosen = shared_dates(context)
    document = sections_of(chosen, datetime.now(UTC))
    if used != committed_uploads(session, organisation.id):
        # Some figures are from before the change and some from after it.
        if looks >= LOOKS:
            raise RuntimeError("The data kept changing.")
        return go_behind()
    files = _files(document)
    if session.get(Report, report.id, populate_existing=True, with_for_update=True) is None:
        return  # deleted while it was made
    report.start_date, report.end_date = document.start, document.end
    report.uploads, report.status, report.finished_at = used, "ready", func.now()
    session.add_all(
        ReportFile(
            report_id=report.id, organisation_id=organisation.id, format=format_, content=content
        )
        for format_, content in files.items()
    )


def _mark_failed(session: Session, payload: dict[str, Any], message: str) -> None:
    report = session.get(Report, uuid.UUID(payload["report_id"]))
    if report and report.status == "waiting":
        report.status, report.failure, report.finished_at = "failed", message, func.now()


register(MAKE, make_report, _mark_failed)
