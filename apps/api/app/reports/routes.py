"""Reports over HTTP. The worker makes them."""

import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Response
from pydantic import BaseModel
from sqlalchemy import delete, func, select

from app.core import audit
from app.core.config import get_settings
from app.core.models import AuditLog, Report, ReportFile
from app.insights.dates import shared_dates
from app.metrics.figure import PeriodOut
from app.metrics.period import Preset
from app.organisations.context import Analyst, OrgContext, Viewer
from app.reports.tasks import ask, committed_uploads

router = APIRouter(prefix="/organisations/{organisation_id}/reports", tags=["reports"])

Format = Literal["pdf", "xlsx"]
MEDIA_TYPES: dict[Format, str] = {
    "pdf": "application/pdf",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


class ReportIn(BaseModel):
    preset: Preset = "last_12_months"
    start: date | None = None
    end: date | None = None


class ReportOut(BaseModel):
    id: uuid.UUID
    status: Literal["waiting", "ready", "failed"]
    period: PeriodOut | None
    """None for a company whose data has no days."""
    failure: str | None
    created_at: datetime
    finished_at: datetime | None
    outdated: bool
    """Whether the data has changed since. The report itself never does."""


class ReportList(BaseModel):
    total: int
    reports: list[ReportOut]


def _out(report: Report, uploads: list[str]) -> ReportOut:
    period = None
    if report.start_date and report.end_date:
        period = PeriodOut(start=report.start_date, end=report.end_date)
    return ReportOut(
        id=report.id,
        status=report.status,
        period=period,
        failure=report.failure,
        created_at=report.created_at,
        finished_at=report.finished_at,
        outdated=report.status == "ready" and report.uploads != uploads,
    )


def _record(context: OrgContext, action: str, report: Report, **detail: str) -> None:
    audit.record(
        context.db,
        action,
        organisation_id=context.organisation.id,
        user_id=context.user_id,
        report=str(report.id),
        **detail,
    )


def _find(context: OrgContext, report_id: uuid.UUID) -> Report:
    report = context.db.scalars(
        select(Report).where(
            Report.id == report_id, Report.organisation_id == context.organisation.id
        )
    ).first()
    if report is None:
        raise HTTPException(404, "There is no such report.")
    return report


@router.get("")
def list_reports(
    context: Viewer,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ReportList:
    """The newest first."""
    db, own = context.db, Report.organisation_id == context.organisation.id
    uploads = committed_uploads(db, context.organisation.id)
    reports = db.scalars(
        select(Report)
        .where(own)
        .order_by(Report.created_at.desc(), Report.id)
        .limit(limit)
        .offset(offset)
    )
    return ReportList(
        total=db.scalar(select(func.count()).select_from(Report).where(own)) or 0,
        reports=[_out(report, uploads) for report in reports],
    )


@router.post("", status_code=201)
def make_report(body: ReportIn, context: Analyst) -> ReportOut:
    db, organisation = context.db, context.organisation
    uploads = committed_uploads(db, organisation.id)
    if not uploads:
        raise HTTPException(409, "Add your data first.")
    # From the audit log, because a deleted report was work as well.
    recent = db.scalar(
        select(func.count())
        .select_from(AuditLog)
        .where(
            AuditLog.organisation_id == organisation.id,
            AuditLog.action == "report_made",
            AuditLog.created_at > datetime.now(UTC) - timedelta(hours=1),
        )
    )
    if recent >= get_settings().max_reports_per_hour:
        raise HTTPException(429, "That is a lot of reports in one hour. Try again later.")
    # Fixed now, so that a later import cannot move the dates that were asked for.
    period = shared_dates(context, body.preset, body.start, body.end).period
    report = Report(
        id=uuid.uuid4(),
        organisation_id=organisation.id,
        status="waiting",
        start_date=period.start if period else None,
        end_date=period.end if period else None,
        uploads=[],
        created_by=context.user_id,
    )
    ask(db, report)
    db.flush()
    _record(context, "report_made", report)
    db.commit()
    db.refresh(report)
    return _out(report, uploads)


@router.delete("/{report_id}", status_code=204)
def delete_report(report_id: uuid.UUID, context: Analyst) -> None:
    report = _find(context, report_id)
    context.db.execute(delete(Report).where(Report.id == report.id))
    _record(context, "report_deleted", report)
    context.db.commit()


@router.get("/{report_id}/file/{format}", response_class=Response)
def download_report(report_id: uuid.UUID, format: Format, context: Viewer) -> Response:
    report = _find(context, report_id)
    file = context.db.get(ReportFile, (report.id, format))
    if file is None:
        raise HTTPException(409, "This report is not ready.")
    content = file.content
    _record(context, "report_downloaded", report, format=format)
    context.db.commit()
    dates = f"{report.start_date}-to-{report.end_date}" if report.start_date else "all-data"
    return Response(
        content,
        media_type=MEDIA_TYPES[format],
        headers={"Content-Disposition": f'attachment; filename="report-{dates}.{format}"'},
    )
