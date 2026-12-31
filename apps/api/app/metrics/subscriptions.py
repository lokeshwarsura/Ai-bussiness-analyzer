"""Subscribers and churn, by calendar month.

A person is a subscriber on a day when one of their subscriptions had started
and had not ended before that day. They cancelled during a month if they were a
subscriber on its first day and not on the first day of the next month. So
changing plan, or coming back within the month, is not cancelling.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import ARRAY, Date, and_, cast, distinct, func, or_, select, type_coerce
from sqlalchemy.orm import Session

from app.analytics.minimums import MINIMUMS
from app.core.models import Organisation, Subscription, Upload
from app.core.numbers import ratio
from app.metrics.figure import Comparison, Exclusion, Figure, PeriodOut, Provenance
from app.metrics.period import Period
from app.metrics.sales import source_uploads

MONTHS = 12
NO_SUBSCRIPTIONS = "Upload your subscriptions to see churn."

DEFINITIONS = {
    "subscribers": "Different customers with a running subscription on that day.",
    "churn": (
        "Of the customers with a subscription on the first day of the month, the share who had "
        "none on the first day of the next month. Changing plan does not count as cancelling."
    ),
}


@dataclass(frozen=True)
class ChurnMonth:
    month: date
    subscribers: int
    cancelled: int
    rate: Decimal


@dataclass(frozen=True)
class Churn:
    known_until: date | None
    figures: list[Figure]
    months: list[ChurnMonth]


def known_range(db: Session, organisation: Organisation) -> Period | None:
    """From the first start to the last start or end that had already happened
    when its file was imported. A later end date is a plan, not a fact."""
    imported = cast(func.timezone(organisation.timezone, Upload.committed_at), Date)
    first, started = db.execute(
        select(func.min(Subscription.start_date), func.max(Subscription.start_date))
        .join(Upload, Upload.id == Subscription.upload_id)
        .where(
            Subscription.organisation_id == organisation.id,
            Subscription.is_current,
            Subscription.start_date <= imported,
        )
    ).one()
    if first is None:
        return None
    ended = db.scalar(
        select(func.max(Subscription.end_date))
        .join(Upload, Upload.id == Subscription.upload_id)
        .where(
            Subscription.organisation_id == organisation.id,
            Subscription.is_current,
            Subscription.end_date <= imported,
        )
    )
    return Period(first, max(started, ended or started))


def running_on(day: Any) -> Any:
    return and_(
        Subscription.start_date <= day,
        or_(Subscription.end_date.is_(None), Subscription.end_date >= day),
    )


def _next_month(day: date) -> date:
    return (day.replace(day=1) + timedelta(days=32)).replace(day=1)


def full_months(known: Period) -> list[date]:
    """First days of the calendar months that the data covers completely."""
    month = known.start if known.start.day == 1 else _next_month(known.start)
    months = []
    while _next_month(month) - timedelta(days=1) <= known.end:
        months.append(month)
        month = _next_month(month)
    return months


def _months(db: Session, organisation: Organisation, starts: list[date]) -> list[ChurnMonth]:
    if not starts:
        return []
    dates = ARRAY(Date)
    month = (
        func.unnest(
            type_coerce(starts, dates), type_coerce([_next_month(day) for day in starts], dates)
        )
        .table_valued("start", "following", name="month")
        .render_derived()
    )
    people = (
        select(
            month.c.start,
            Subscription.customer_ref,
            func.bool_or(running_on(month.c.start)).label("had"),
            func.bool_or(running_on(month.c.following)).label("kept"),
        )
        .select_from(month)
        .join(
            Subscription,
            and_(Subscription.organisation_id == organisation.id, Subscription.is_current),
        )
        .group_by(month.c.start, Subscription.customer_ref)
        .subquery()
    )
    rows = db.execute(
        select(
            people.c.start,
            func.count().label("subscribers"),
            func.count().filter(~people.c.kept).label("cancelled"),
        )
        .where(people.c.had)
        .group_by(people.c.start)
        .order_by(people.c.start)
    ).all()
    return [
        ChurnMonth(row.start, row.subscribers, row.cancelled, ratio(row.cancelled, row.subscribers))
        for row in rows
    ]


def _month(day: date) -> PeriodOut:
    return PeriodOut(start=day, end=_next_month(day) - timedelta(days=1))


def churn(db: Session, organisation: Organisation) -> Churn:
    known = known_range(db, organisation)
    now = datetime.now(UTC)

    def figure(key: str, label: str, unit: Any, period: PeriodOut | None, **rest: Any) -> Figure:
        return Figure(
            key=key,
            label=label,
            unit=unit,
            currency=None,
            provenance=Provenance(
                definition=DEFINITIONS[key],
                period=period,
                records_used=rows,
                record_name="subscriptions",
                excluded=excluded,
                uploads=uploads,
                calculated_at=now,
            ),
            **rest,
        )

    rows, uploads, excluded = 0, [], []
    if known is None:
        missing = {"value": None, "reason": NO_SUBSCRIPTIONS, "needs_upload": "subscriptions"}
        return Churn(
            None,
            [
                figure("subscribers", "Subscribers", "count", None, **missing),
                figure("churn", "Churn", "ratio", None, **missing),
            ],
            [],
        )

    here = and_(Subscription.organisation_id == organisation.id, Subscription.is_current)
    rows, upload_ids, subscribers = db.execute(
        select(
            func.count(),
            func.array_agg(distinct(Subscription.upload_id)),
            func.count(distinct(Subscription.customer_ref)).filter(running_on(known.end)),
        ).where(here)
    ).one()
    uploads, skipped = source_uploads(db, frozenset(upload_ids))
    if skipped:
        excluded = [Exclusion(reason="Rows skipped when these files were imported", count=skipped)]

    months = _months(db, organisation, full_months(known)[-MONTHS:])
    today = PeriodOut(start=known.end, end=known.end)
    figures = [figure("subscribers", "Subscribers", "count", today, value=Decimal(subscribers))]
    if len(months) < MINIMUMS.churn_full_periods:
        figures.append(
            figure(
                "churn",
                "Churn",
                "ratio",
                PeriodOut(start=known.start, end=known.end),
                value=None,
                reason=(
                    f"Churn needs {MINIMUMS.churn_full_periods} full calendar months with "
                    f"subscribers. Your data has {len(months)}."
                ),
            )
        )
        return Churn(known.end, figures, [])

    before, latest = months[-2:]
    figures.append(
        figure(
            "churn",
            f"Churn in {latest.month:%B %Y}",
            "ratio",
            _month(latest.month),
            value=latest.rate,
            comparisons=[
                Comparison(
                    basis="previous_period",
                    period=_month(before.month),
                    value=before.rate,
                    change=latest.rate - before.rate,
                    change_unit="points",
                )
            ],
        )
    )
    return Churn(known.end, figures, months)
