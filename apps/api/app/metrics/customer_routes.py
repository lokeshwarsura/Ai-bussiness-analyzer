"""Customers over HTTP. No calculation happens in this file."""

from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from app.analytics import runs
from app.analytics.minimums import MINIMUMS
from app.core.models import Customer, CustomerOrder, Subscription
from app.core.numbers import ExactDecimal
from app.insights.customer import Suggestion, suggest, why_quiet
from app.metrics import customers, subscriptions
from app.metrics.customers import CustomerSort, GapBasis, SegmentKey
from app.metrics.figure import Analysis, Figure, PeriodOut, Provenance
from app.metrics.period import Period
from app.metrics.remembered import remembered
from app.metrics.routes import Dates, InDates, period_out
from app.metrics.sales import data_range, line_sources
from app.organisations.context import OrgContext, Viewer

router = APIRouter(prefix="/organisations/{organisation_id}/customers", tags=["customers"])

Limit = Annotated[int, Query(ge=1, le=200)]
Offset = Annotated[int, Query(ge=0)]


class CustomerSummary(BaseModel):
    data: PeriodOut | None
    period: PeriodOut | None
    figures: list[Figure]


class LimitsOut(BaseModel):
    """Scores begin where these values end. Fewer days is better."""

    recent_days: int
    quiet_days: int
    purchases_low: int
    purchases_high: int
    revenue_low: ExactDecimal
    revenue_high: ExactDecimal


class SegmentOut(BaseModel):
    key: SegmentKey
    customers: int
    share: ExactDecimal
    revenue: ExactDecimal
    revenue_share: ExactDecimal | None


class Segments(Analysis):
    currency: str
    limits: LimitsOut | None = None
    segments: list[SegmentOut] = Field(default_factory=list)


class CustomerOut(BaseModel):
    customer_id: str
    first_purchase: date
    last_purchase: date
    purchases: int
    revenue: ExactDecimal
    segment: SegmentKey | None


class CustomerList(BaseModel):
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    currency: str
    reason: str | None = None
    needs_upload: str | None = None
    total: int = 0
    customers: list[CustomerOut] = Field(default_factory=list)


class LapsingOut(BaseModel):
    customer_id: str
    last_purchase: date
    quiet_days: int
    usual_gap: int
    basis: GapBasis
    why: str
    purchases: int
    revenue: ExactDecimal


class LapsingCustomers(Analysis):
    currency: str
    total: int = 0
    revenue: ExactDecimal | None = None
    """What these customers have brought in so far."""
    subscribers_left_out: int = 0
    customers: list[LapsingOut] = Field(default_factory=list)


class CohortOut(BaseModel):
    month: date
    customers: int
    came_back: list[ExactDecimal | None]


class Cohorts(Analysis):
    windows: list[int]
    months: list[CohortOut] = Field(default_factory=list)


class ChurnMonthOut(BaseModel):
    month: date
    subscribers: int
    cancelled: int
    rate: ExactDecimal


class Churn(BaseModel):
    known_until: date | None
    figures: list[Figure]
    months: list[ChurnMonthOut]


class ScoresOut(BaseModel):
    recency: int
    frequency: int
    value: int
    segment: SegmentKey
    limits: LimitsOut


class SubscriptionOut(BaseModel):
    start_date: date
    end_date: date | None
    plan: str | None
    price: ExactDecimal | None
    currency: str


class RiskOut(BaseModel):
    chance: ExactDecimal
    horizon_days: int
    reasons: list[str]


class CustomerDetail(BaseModel):
    customer_id: str
    currency: str
    until: date | None
    """The day this is about: the latest order in the data."""
    signup_date: date | None
    region: str | None
    segment_in_file: str | None
    orders: int
    purchases: int
    first_purchase: date | None
    last_purchase: date | None
    revenue: ExactDecimal | None
    orders_in_other_currencies: int
    """Left out of everything above."""
    scores: ScoresOut | None
    no_scores_reason: str | None
    gap: LapsingOut | None
    lapsing: bool
    subscribed: bool
    subscriptions: list[SubscriptionOut]
    risk: RiskOut | None
    suggestion: Suggestion | None


def _day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


class _Ready:
    """The data an analysis is about, or the reason there is nothing to analyse."""

    def __init__(self, chosen: Dates, definition: str) -> None:
        self.db = chosen.context.db
        self.organisation = chosen.context.organisation
        self.reason: str | None = None
        self.needs: str | None = None
        self.provenance = Provenance(
            definition=definition,
            period=None,
            records_used=0,
            record_name="orders",
            excluded=[],
            uploads=[],
            calculated_at=datetime.now(UTC),
        )
        if chosen.data is None or chosen.period is None:
            self.reason, self.needs = "Upload your sales to see this.", "sales"
            return
        until = customers.last_day(chosen.data, chosen.period)
        if until is None:
            self.reason = f"Your data starts on {_day(chosen.data.start)}, after this period."
            return
        self.data, self.until = chosen.data, until
        self.base = customers.base(self.db, self.organisation, self.data, until)
        covered = Period(self.data.start, until)
        uploads, excluded = line_sources(self.db, self.organisation, covered)
        self.provenance.period = period_out(covered)
        self.provenance.records_used = self.base.orders
        self.provenance.excluded = [*excluded, *self.base.excluded]
        self.provenance.uploads = uploads
        if not self.base.customers:
            self.reason, self.needs = customers.NO_CUSTOMER_IDS, "sales"

    @property
    def out(self) -> dict[str, Any]:
        return {
            "reason": self.reason,
            "needs_upload": self.needs,
            "provenance": self.provenance,
        }


def _too_few(found: int) -> str:
    return (
        f"Segments need {MINIMUMS.segments_customers} customers with a purchase. "
        f"Your data has {found}."
    )


@remembered(router, "/summary")
def read_customer_summary(chosen: InDates) -> CustomerSummary:
    context = chosen.context
    return CustomerSummary(
        data=period_out(chosen.data),
        period=period_out(chosen.period),
        figures=customers.summary(context.db, context.organisation, chosen.period, chosen.data),
    )


@remembered(router, "/segments")
def read_segments(chosen: InDates) -> Segments:
    ready = _Ready(chosen, customers.DEFINITIONS["segments"])
    currency = ready.organisation.currency
    if not ready.reason and ready.base.customers < MINIMUMS.segments_customers:
        ready.reason = _too_few(ready.base.customers)
    if ready.reason:
        return Segments(**ready.out, currency=currency)
    limits, rows = customers.segments(ready.db, ready.organisation, ready.data, ready.until)
    return Segments(
        **ready.out,
        currency=currency,
        limits=LimitsOut.model_validate(limits, from_attributes=True),
        segments=[SegmentOut.model_validate(row, from_attributes=True) for row in rows],
    )


@remembered(router, "/list")
def list_customers(
    chosen: InDates,
    segment: SegmentKey | None = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    sort: CustomerSort = "revenue",
    limit: Limit = 25,
    offset: Offset = 0,
) -> CustomerList:
    context = chosen.context
    db, organisation = context.db, context.organisation
    until = chosen.data and chosen.period and customers.last_day(chosen.data, chosen.period)
    if chosen.data is None or until is None:
        return CustomerList(
            currency=organisation.currency,
            reason="There are no orders up to the end of this period.",
            needs_upload=None if chosen.data else "sales",
        )
    base = customers.base(db, organisation, chosen.data, until)
    if not base.customers:
        return CustomerList(
            currency=organisation.currency, reason=customers.NO_CUSTOMER_IDS, needs_upload="sales"
        )
    segmented = base.customers >= MINIMUMS.segments_customers
    if segment and not segmented:
        return CustomerList(currency=organisation.currency, reason=_too_few(base.customers))
    total, rows = customers.customer_list(
        db,
        organisation,
        chosen.data,
        until,
        segmented=segmented,
        segment=segment,
        search=search,
        sort=sort,
        limit=limit,
        offset=offset,
    )
    return CustomerList(
        currency=organisation.currency,
        total=total,
        customers=[CustomerOut.model_validate(row, from_attributes=True) for row in rows],
    )


def _lapsing_out(row: customers.Lapsing) -> LapsingOut:
    return LapsingOut(
        customer_id=row.customer_id,
        last_purchase=row.last_purchase,
        quiet_days=row.quiet_days,
        usual_gap=row.usual_gap,
        basis=row.basis,
        why=why_quiet(row),
        purchases=row.purchases,
        revenue=row.revenue,
    )


@remembered(router, "/lapsing")
def read_lapsing(
    chosen: InDates,
    sort: Literal["revenue", "recent"] = "revenue",
    limit: Limit = 10,
    offset: Offset = 0,
) -> LapsingCustomers:
    ready = _Ready(chosen, customers.DEFINITIONS["lapsing"])
    currency = ready.organisation.currency
    if not ready.reason and not customers.enough_history(ready.data, ready.until):
        ready.reason = (
            f"This needs {MINIMUMS.lapsing_months} months of sales. Yours run from "
            f"{_day(ready.data.start)} to {_day(ready.until)}."
        )
    if ready.reason:
        return LapsingCustomers(**ready.out, currency=currency)
    found = customers.lapsing(
        ready.db, ready.organisation, ready.data, ready.until, sort, limit, offset
    )
    if not found.repeats:
        ready.reason = "No customer has bought on two different days yet, so no gap is usual."
        return LapsingCustomers(**ready.out, currency=currency)
    return LapsingCustomers(
        **ready.out,
        currency=currency,
        total=found.total,
        revenue=found.revenue,
        subscribers_left_out=found.subscribers,
        customers=[_lapsing_out(row) for row in found.customers],
    )


@remembered(router, "/cohorts")
def read_cohorts(chosen: InDates) -> Cohorts:
    ready = _Ready(chosen, customers.DEFINITIONS["cohorts"])
    windows = list(customers.WINDOWS)
    if ready.reason:
        return Cohorts(**ready.out, windows=windows)
    rows = customers.cohorts(ready.db, ready.organisation, ready.data, ready.until)
    return Cohorts(
        **ready.out,
        windows=windows,
        months=[CohortOut.model_validate(row, from_attributes=True) for row in rows],
    )


@remembered(router, "/churn")
def read_churn(context: Viewer) -> Churn:
    """Always the latest full months. Subscriptions have their own last day, and
    a company may have subscriptions and no sales."""
    return Churn.model_validate(
        subscriptions.churn(context.db, context.organisation), from_attributes=True
    )


def _risk(context: OrgContext, customer: str) -> RiskOut | None:
    _, run = runs.latest(context.db, context.organisation.id, "churn_risk")
    if run is None or run.result is None:
        return None
    for item in run.result["customers"]:
        if item["customer_id"] == customer:
            return RiskOut(
                chance=item["chance"],
                horizon_days=run.result["horizon_days"],
                reasons=item["reasons"],
            )
    return None


@router.get("/customer")
def read_customer(
    context: Viewer, customer_id: Annotated[str, Query(max_length=200)]
) -> CustomerDetail:
    db, organisation = context.db, context.organisation
    profile = db.scalars(
        select(Customer).where(
            Customer.organisation_id == organisation.id,
            Customer.is_current,
            Customer.customer_ref == customer_id,
        )
    ).first()
    plans = db.scalars(
        select(Subscription)
        .where(
            Subscription.organisation_id == organisation.id,
            Subscription.is_current,
            Subscription.customer_ref == customer_id,
        )
        .order_by(Subscription.start_date.desc())
    ).all()
    own_currency = CustomerOrder.currency == organisation.currency
    ordered, foreign = db.execute(
        select(func.count(), func.count().filter(~own_currency)).where(
            CustomerOrder.organisation_id == organisation.id,
            CustomerOrder.is_current,
            CustomerOrder.customer_ref == customer_id,
        )
    ).one()
    if profile is None and not plans and not ordered:
        raise HTTPException(404, "There is no such customer.")

    data = data_range(db, organisation)
    person = scores = gap = None
    reason = "Upload your sales to see this."
    if data:
        until = data.end
        person = customers.person(db, organisation, data, until, customer_id)
        found = customers.base(db, organisation, data, until).customers
        if not person.purchases:
            reason = "They have not bought anything, so they are in no segment."
        elif found < MINIMUMS.segments_customers:
            reason = _too_few(found)
        else:
            reason = None
            scores = customers.scores_of(db, organisation, data, until, customer_id)
        if person.purchases and customers.enough_history(data, until):
            gap = customers.gap_of(db, organisation, data, until, customer_id)
    if foreign and not (person and person.purchases):
        reason = (
            f"Their orders are in another currency than {organisation.currency}, "
            "so they are in no segment."
        )
    # The same day as in the list of lapsing customers, so the two agree.
    known = data or (subscriptions.known_range(db, organisation) if plans else None)
    subscribed = bool(known) and any(
        item.start_date <= known.end and (item.end_date is None or item.end_date >= known.end)
        for item in plans
    )
    risk = _risk(context, customer_id)
    late = bool(gap and not subscribed and gap.quiet_days > gap.usual_gap)
    return CustomerDetail(
        customer_id=customer_id,
        currency=organisation.currency,
        until=data.end if data else None,
        signup_date=profile.signup_date if profile else None,
        region=profile.region if profile else None,
        segment_in_file=profile.segment if profile else None,
        orders=person.orders if person else 0,
        purchases=person.purchases if person else 0,
        first_purchase=person.first_purchase if person else None,
        last_purchase=person.last_purchase if person else None,
        revenue=person.revenue if person and person.orders else None,
        orders_in_other_currencies=foreign,
        scores=ScoresOut.model_validate(scores, from_attributes=True) if scores else None,
        no_scores_reason=reason,
        gap=_lapsing_out(gap) if gap else None,
        lapsing=late,
        subscribed=subscribed,
        subscriptions=[
            SubscriptionOut.model_validate(item, from_attributes=True) for item in plans
        ],
        risk=risk,
        suggestion=suggest(
            scores,
            gap,
            risk.reasons if risk else None,
            subscribed,
            data.end if data else date.min,
            person.first_purchase if person else None,
        ),
    )
