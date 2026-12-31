"""Who the customers are: segments, coming back, and going quiet.

Everything starts from the same order lines as the sales figures. A purchase is
an order whose lines add up to more than zero, so a return is not a purchase,
but it does lower what the customer brought in.

"Until" is the last day that counts. It is never later than the latest order,
because after that day everybody would look quiet.
"""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import (
    ColumnElement,
    Date,
    Subquery,
    and_,
    case,
    cast,
    distinct,
    func,
    or_,
    select,
    true,
)
from sqlalchemy.orm import Session

from app.analytics.minimums import MINIMUMS
from app.core.models import Customer, Organisation, Subscription
from app.core.numbers import money_per, ratio
from app.metrics.figure import Basis, Exclusion, Figure, PeriodOut, Provenance, compare
from app.metrics.period import Period
from app.metrics.sales import SalesFilter, _facts, contains, line_sources, paged

NO_CUSTOMER_IDS = "None of these orders has a customer ID. Map that column in your Sales upload."
_UNNAMED = "Orders without a customer ID"
_ONLY_RETURNS = "Customers with returns only"

DEFINITIONS = {
    "customers": (
        "Number of different customer IDs with a purchase. A purchase is an order that adds up to "
        "more than zero."
    ),
    "new_customers": "Customers whose first purchase in your data falls in this period.",
    "retention": (
        "Of the customers who bought in the period before, the share who bought again in this one."
    ),
    "revenue_per_customer": (
        "Revenue from the customers who bought in this period, after their returns, divided by the "
        "number of those customers."
    ),
    "segments": (
        "Each customer is scored from 1 to 3 on how recently, how often and for how much they "
        "bought. The limits are the values that a third and two thirds of your customers do not "
        "exceed. The scores decide the segment."
    ),
    "lapsing": (
        "Customers who have not bought for longer than their usual gap. The usual gap is their own "
        "longest gap between purchases. For customers with fewer than "
        f"{MINIMUMS.lapsing_own_gaps + 1} purchase days, it is the gap that 9 in 10 repeat "
        "purchases of their segment, or of all customers, stay within."
    ),
    "cohorts": (
        "Customers by the month of their first purchase in your data, and the share who bought "
        "again on a later day within so many days."
    ),
}


def _orders(
    organisation: Organisation, period: Period, filters: SalesFilter | None = None
) -> Subquery:
    """One row per order: who, when, and what its lines add up to."""
    facts = _facts(organisation, period, filters or SalesFilter()).subquery()
    return (
        select(
            facts.c.order_ref,
            facts.c.customer_ref.label("customer"),
            facts.c.order_date.label("day"),
            func.sum(facts.c.amount).label("amount"),
        )
        .group_by(facts.c.order_ref, facts.c.customer_ref, facts.c.order_date)
        .subquery()
    )


def last_day(data: Period, period: Period) -> date | None:
    """The day the customer analyses are for. None before the first order."""
    until = min(period.end, data.end)
    return until if until >= data.start else None


# --- Headline figures ------------------------------------------------------------


@dataclass(frozen=True)
class Buyers:
    customers: int
    new: int
    # Customers of the period before, and how many of them bought again.
    earlier: int
    returned: int
    revenue: Decimal
    orders: int
    unnamed_orders: int


def _buyers(db: Session, organisation: Organisation, period: Period, data: Period) -> Buyers:
    orders = _orders(organisation, Period(min(data.start, period.start), period.end))
    before = period.previous()
    bought = orders.c.amount > 0
    now = orders.c.day >= period.start
    people = (
        select(
            orders.c.customer,
            func.min(orders.c.day).filter(bought).label("first"),
            func.count().filter(bought, now).label("now"),
            func.count()
            .filter(bought, orders.c.day.between(before.start, before.end))
            .label("before"),
            func.count().filter(now).label("orders"),
            func.coalesce(func.sum(orders.c.amount).filter(now), Decimal(0)).label("revenue"),
        )
        .where(orders.c.customer.is_not(None))
        .group_by(orders.c.customer)
        .subquery()
    )
    here = people.c.now > 0
    earlier = people.c.before > 0
    row = db.execute(
        select(
            func.count().filter(here).label("customers"),
            func.count().filter(here, people.c.first >= period.start).label("new"),
            func.count().filter(earlier).label("earlier"),
            func.count().filter(earlier, here).label("returned"),
            func.coalesce(func.sum(people.c.revenue).filter(here), Decimal(0)).label("revenue"),
            func.coalesce(func.sum(people.c.orders).filter(here), 0).label("orders"),
        ).select_from(people)
    ).one()
    unnamed = db.scalar(
        select(func.count()).select_from(orders).where(orders.c.customer.is_(None), now)
    )
    return Buyers(
        customers=row.customers,
        new=row.new,
        earlier=row.earlier,
        returned=row.returned,
        revenue=row.revenue,
        orders=int(row.orders),
        unnamed_orders=unnamed,
    )


@dataclass(frozen=True)
class _Metric:
    key: str
    label: str
    unit: Literal["money", "count", "ratio"]


METRICS = (
    _Metric("customers", "Customers", "count"),
    _Metric("new_customers", "New customers", "count"),
    _Metric("retention", "Came back", "ratio"),
    _Metric("revenue_per_customer", "Revenue per customer", "money"),
)


def _day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _value(metric: _Metric, found: Buyers, period: Period, data: Period) -> Decimal | str:
    if not found.customers and metric.key != "retention":
        if found.unnamed_orders:
            return NO_CUSTOMER_IDS
        return "No customer bought anything in this period."
    match metric.key:
        case "customers":
            return Decimal(found.customers)
        case "new_customers":
            if period.start <= data.start:
                return (
                    f"Your data starts on {_day(data.start)}, so there is no telling who bought "
                    "before this period."
                )
            return Decimal(found.new)
        case "retention":
            if period.previous().start < data.start:
                return (
                    f"Your data starts on {_day(data.start)}, after the period before this one "
                    "begins."
                )
            if not found.earlier:
                return "No customer bought anything in the period before."
            return ratio(found.returned, found.earlier)
    return money_per(found.revenue, found.customers)


def summary(
    db: Session, organisation: Organisation, period: Period | None, data: Period | None
) -> list[Figure]:
    now = datetime.now(UTC)
    if period is None or data is None:
        return [
            Figure(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                currency=organisation.currency if metric.unit == "money" else None,
                value=None,
                reason="Upload your sales to see this.",
                needs_upload="sales",
                provenance=Provenance(
                    definition=DEFINITIONS[metric.key],
                    period=None,
                    records_used=0,
                    record_name="orders",
                    excluded=[],
                    uploads=[],
                    calculated_at=now,
                ),
            )
            for metric in METRICS
        ]

    found = _buyers(db, organisation, period, data)
    earlier: list[tuple[Basis, Period, Buyers | None]] = []
    for basis, other in (("previous_period", period.previous()), ("last_year", period.last_year())):
        covered = other.start >= data.start
        earlier.append((basis, other, _buyers(db, organisation, other, data) if covered else None))
    uploads, excluded = line_sources(db, organisation, period)
    if found.unnamed_orders:
        excluded.append(Exclusion(reason=_UNNAMED, count=found.unnamed_orders))

    figures = []
    for metric in METRICS:
        value = _value(metric, found, period, data)
        missing = isinstance(value, str)
        comparisons = [
            compare(
                metric.unit,
                value,
                basis,
                other,
                before and _value(metric, before, other, data),
                data,
            )
            for basis, other, before in earlier
        ]
        figures.append(
            Figure(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                currency=organisation.currency if metric.unit == "money" else None,
                value=None if missing else value,
                reason=value if missing else None,
                needs_upload="sales" if value == NO_CUSTOMER_IDS else None,
                provenance=Provenance(
                    definition=DEFINITIONS[metric.key],
                    period=PeriodOut(start=period.start, end=period.end),
                    records_used=found.orders,
                    record_name="orders",
                    excluded=excluded,
                    uploads=uploads,
                    calculated_at=now,
                ),
                comparisons=[item for item in comparisons if item],
            )
        )
    return figures


# --- Segments ----------------------------------------------------------------------

SegmentKey = Literal["best", "regular", "new", "occasional", "slipping", "quiet"]
SEGMENTS: tuple[SegmentKey, ...] = ("best", "regular", "new", "occasional", "slipping", "quiet")


@dataclass(frozen=True)
class Limits:
    """Where a score of 1, 2 or 3 begins. A value on a limit gets the lower
    score, except for days, where fewer is better."""

    recent_days: int
    quiet_days: int
    purchases_low: int
    purchases_high: int
    revenue_low: Decimal
    revenue_high: Decimal


@dataclass(frozen=True)
class SegmentRow:
    key: SegmentKey
    customers: int
    share: Decimal
    revenue: Decimal
    revenue_share: Decimal | None


@dataclass(frozen=True)
class Base:
    """How much there is to work with, and what had to be left out."""

    customers: int
    only_returns: int
    orders: int
    unnamed_orders: int

    @property
    def excluded(self) -> list[Exclusion]:
        return [
            Exclusion(reason=reason, count=count)
            for reason, count in (
                (_UNNAMED, self.unnamed_orders),
                (_ONLY_RETURNS, self.only_returns),
            )
            if count
        ]


def _people(orders: Subquery) -> Subquery:
    """One row per customer with at least one purchase."""
    bought = orders.c.amount > 0
    purchases = func.count().filter(bought)
    return (
        select(
            orders.c.customer,
            func.min(orders.c.day).filter(bought).label("first"),
            func.max(orders.c.day).filter(bought).label("last"),
            purchases.label("purchases"),
            func.sum(orders.c.amount).label("revenue"),
        )
        .where(orders.c.customer.is_not(None))
        .group_by(orders.c.customer)
        .having(purchases > 0)
        .subquery()
    )


def base(db: Session, organisation: Organisation, data: Period, until: date) -> Base:
    orders = _orders(organisation, Period(data.start, until))
    named = orders.c.customer.is_not(None)
    everyone, with_purchase, named_orders, unnamed = db.execute(
        select(
            func.count(distinct(orders.c.customer)),
            func.count(distinct(case((orders.c.amount > 0, orders.c.customer)))),
            func.count().filter(named),
            func.count().filter(~named),
        )
    ).one()
    return Base(with_purchase, everyone - with_purchase, named_orders, unnamed)


def limits(db: Session, organisation: Organisation, data: Period, until: date) -> Limits:
    people = _people(_orders(organisation, Period(data.start, until)))
    days = cast(until, Date) - people.c.last
    return Limits(
        *db.execute(
            select(
                *(
                    func.percentile_disc(share).within_group(column)
                    for column in (days, people.c.purchases, people.c.revenue)
                    for share in (1 / 3, 2 / 3)
                )
            )
        ).one()
    )


def _scored(organisation: Organisation, data: Period, until: date, limit: Limits) -> Subquery:
    people = _people(_orders(organisation, Period(data.start, until)))
    days = cast(until, Date) - people.c.last
    recency = case((days <= limit.recent_days, 3), (days <= limit.quiet_days, 2), else_=1)
    frequency = case(
        (people.c.purchases > limit.purchases_high, 3),
        (people.c.purchases > limit.purchases_low, 2),
        else_=1,
    )
    value = case(
        (people.c.revenue > limit.revenue_high, 3),
        (people.c.revenue > limit.revenue_low, 2),
        else_=1,
    )
    segment = case(
        (cast(until, Date) - people.c.first <= limit.recent_days, "new"),
        (and_(recency == 3, frequency == 3, value == 3), "best"),
        (and_(recency == 1, or_(frequency >= 2, value == 3)), "slipping"),
        (recency == 1, "quiet"),
        (frequency >= 2, "regular"),
        else_="occasional",
    )
    return select(
        people,
        recency.label("recency"),
        frequency.label("frequency"),
        value.label("value"),
        segment.label("segment"),
    ).subquery()


def segments(
    db: Session, organisation: Organisation, data: Period, until: date
) -> tuple[Limits, list[SegmentRow]]:
    limit = limits(db, organisation, data, until)
    scored = _scored(organisation, data, until, limit)
    rows = {
        row.segment: row
        for row in db.execute(
            select(
                scored.c.segment,
                func.count().label("customers"),
                func.sum(scored.c.revenue).label("revenue"),
            ).group_by(scored.c.segment)
        )
    }
    people = sum(row.customers for row in rows.values())
    revenue = sum((row.revenue for row in rows.values()), Decimal(0))
    return limit, [
        SegmentRow(
            key=key,
            customers=rows[key].customers if key in rows else 0,
            share=ratio(rows[key].customers if key in rows else 0, people),
            revenue=rows[key].revenue if key in rows else Decimal(0),
            revenue_share=(
                ratio(rows[key].revenue if key in rows else 0, revenue) if revenue > 0 else None
            ),
        )
        for key in SEGMENTS
    ]


@dataclass(frozen=True)
class CustomerRow:
    customer_id: str
    first_purchase: date
    last_purchase: date
    purchases: int
    revenue: Decimal
    segment: SegmentKey | None


CustomerSort = Literal["revenue", "recent", "purchases"]


def customer_list(
    db: Session,
    organisation: Organisation,
    data: Period,
    until: date,
    *,
    segmented: bool,
    segment: SegmentKey | None,
    search: str | None,
    sort: CustomerSort,
    limit: int,
    offset: int,
) -> tuple[int, list[CustomerRow]]:
    if segmented:
        rule = limits(db, organisation, data, until)
        people = _scored(organisation, data, until, rule)
    else:
        people = _people(_orders(organisation, Period(data.start, until)))
    order = {
        "revenue": people.c.revenue.desc(),
        "recent": people.c.last.desc(),
        "purchases": people.c.purchases.desc(),
    }[sort]
    found, rows = paged(
        db,
        select(people).where(
            contains(search, people.c.customer) if search else true(),
            people.c.segment == segment if segmented and segment else true(),
        ),
        [order, people.c.customer],
        limit,
        offset,
    )
    return found, [
        CustomerRow(
            customer_id=row.customer,
            first_purchase=row.first,
            last_purchase=row.last,
            purchases=row.purchases,
            revenue=row.revenue,
            segment=row.segment if segmented else None,
        )
        for row in rows
    ]


# --- Going quiet -------------------------------------------------------------------

GapBasis = Literal["own", "segment", "all"]


@dataclass(frozen=True)
class Lapsing:
    customer_id: str
    last_purchase: date
    quiet_days: int
    usual_gap: int
    basis: GapBasis
    group: str | None
    """The segment in the Customers file, when the gap is that of the segment."""
    purchases: int
    revenue: Decimal


def after_months(day: date, months: int) -> date:
    """The same day so many months later, or the last day of a shorter month."""
    first = (day.replace(day=1) + timedelta(days=31 * months)).replace(day=1)
    last = (first + timedelta(days=31)).replace(day=1) - timedelta(days=1)
    return min(first + timedelta(days=day.day - 1), last)


def enough_history(data: Period, until: date) -> bool:
    return after_months(data.start, MINIMUMS.lapsing_months) <= until + timedelta(days=1)


def running_subscription(organisation: Organisation, customer: Any, day: date) -> ColumnElement:
    return (
        select(Subscription.id)
        .where(
            Subscription.organisation_id == organisation.id,
            Subscription.is_current,
            Subscription.customer_ref == customer,
            Subscription.start_date <= day,
            or_(Subscription.end_date.is_(None), Subscription.end_date >= day),
        )
        .exists()
    )


def _gaps(organisation: Organisation, data: Period, until: date) -> Subquery:
    """Every customer with their usual gap, whatever it is based on. The gap is
    empty when nobody has bought twice."""
    orders = _orders(organisation, Period(data.start, until))
    people = _people(orders)
    # Two orders on one day are one visit, so there is no gap between them.
    days = (
        select(orders.c.customer, orders.c.day)
        .where(orders.c.customer.is_not(None), orders.c.amount > 0)
        .distinct()
        .subquery()
    )
    earlier = func.lag(days.c.day).over(partition_by=days.c.customer, order_by=days.c.day)
    waits = select(days.c.customer, (days.c.day - earlier).label("gap")).subquery()
    gaps = select(waits).where(waits.c.gap.is_not(None)).cte("gaps")
    segment_of = (
        select(Customer.customer_ref, Customer.segment)
        .where(
            Customer.organisation_id == organisation.id,
            Customer.is_current,
            Customer.segment.is_not(None),
        )
        .cte("segment_of")
    )

    def nine_in_ten(column: ColumnElement) -> ColumnElement:
        return func.percentile_disc(0.9).within_group(column)

    own = (
        select(gaps.c.customer, func.count().label("count"), func.max(gaps.c.gap).label("longest"))
        .group_by(gaps.c.customer)
        .subquery()
    )
    group = (
        select(segment_of.c.segment, nine_in_ten(gaps.c.gap).label("gap"))
        .join(segment_of, segment_of.c.customer_ref == gaps.c.customer)
        .group_by(segment_of.c.segment)
        .having(func.count() >= MINIMUMS.lapsing_group_gaps)
        .subquery()
    )
    everyone = select(nine_in_ten(gaps.c.gap)).scalar_subquery()
    has_own = func.coalesce(own.c.count, 0) >= MINIMUMS.lapsing_own_gaps
    return (
        select(
            people,
            (cast(until, Date) - people.c.last).label("quiet"),
            case((has_own, own.c.longest), else_=func.coalesce(group.c.gap, everyone)).label(
                "usual"
            ),
            case((has_own, "own"), (group.c.gap.is_not(None), "segment"), else_="all").label(
                "basis"
            ),
            group.c.segment.label("customer_group"),
        )
        .outerjoin(own, own.c.customer == people.c.customer)
        .outerjoin(segment_of, segment_of.c.customer_ref == people.c.customer)
        .outerjoin(group, group.c.segment == segment_of.c.segment)
        .subquery()
    )


def _lapsing_row(row: Any) -> Lapsing:
    return Lapsing(
        customer_id=row.customer,
        last_purchase=row.last,
        quiet_days=row.quiet,
        usual_gap=row.usual,
        basis=row.basis,
        group=row.customer_group if row.basis == "segment" else None,
        purchases=row.purchases,
        revenue=row.revenue,
    )


@dataclass(frozen=True)
class LapsingList:
    total: int
    revenue: Decimal
    subscribers: int
    repeats: bool
    """False when nobody has bought twice, so no gap is known."""
    customers: list[Lapsing]


def lapsing(
    db: Session,
    organisation: Organisation,
    data: Period,
    until: date,
    sort: Literal["revenue", "recent"],
    limit: int,
    offset: int,
) -> LapsingList:
    gaps = _gaps(organisation, data, until)
    # Used for the totals and for the page, and worked out once.
    listed = select(
        gaps, running_subscription(organisation, gaps.c.customer, until).label("subscribed")
    ).cte("listed")
    late = listed.c.quiet > listed.c.usual
    totals = select(
        func.count().filter(late, ~listed.c.subscribed).label("all_late"),
        func.coalesce(
            func.sum(listed.c.revenue).filter(late, ~listed.c.subscribed), Decimal(0)
        ).label("all_revenue"),
        func.count().filter(late, listed.c.subscribed).label("subscribers"),
        func.count(listed.c.usual).label("known"),
    ).subquery()

    def order(columns: Any) -> ColumnElement:
        return columns.revenue.desc() if sort == "revenue" else columns.last.desc()

    page = (
        select(listed)
        .where(late, ~listed.c.subscribed)
        .order_by(order(listed.c), listed.c.customer)
        .limit(limit)
        .offset(offset)
        .subquery()
    )
    rows = db.execute(
        select(totals, page)
        .select_from(totals.outerjoin(page, true()))
        .order_by(order(page.c), page.c.customer)
    ).all()
    found = rows[0]
    return LapsingList(
        total=found.all_late,
        revenue=found.all_revenue,
        subscribers=found.subscribers,
        repeats=found.known > 0,
        # A page past the end is one row with the totals and no customer.
        customers=[_lapsing_row(row) for row in rows if row.customer is not None],
    )


def gap_of(
    db: Session, organisation: Organisation, data: Period, until: date, customer: str
) -> Lapsing | None:
    """One customer's usual gap, whether or not they have passed it."""
    gaps = _gaps(organisation, data, until)
    row = db.execute(
        select(gaps).where(gaps.c.customer == customer, gaps.c.usual.is_not(None))
    ).first()
    return _lapsing_row(row) if row else None


# --- Coming back -------------------------------------------------------------------

WINDOWS = (30, 90, 180, 365)
COHORTS = 12


@dataclass(frozen=True)
class Cohort:
    month: date
    customers: int
    # One share per window. None while some of these customers had fewer days.
    came_back: list[Decimal | None]


def cohorts(db: Session, organisation: Organisation, data: Period, until: date) -> list[Cohort]:
    orders = _orders(organisation, Period(data.start, until))
    bought = (
        select(
            orders.c.customer,
            orders.c.day,
            func.min(orders.c.day).over(partition_by=orders.c.customer).label("first"),
        )
        .where(orders.c.customer.is_not(None), orders.c.amount > 0)
        .subquery()
    )
    people = (
        select(
            bought.c.customer,
            bought.c.first,
            func.min(bought.c.day).filter(bought.c.day > bought.c.first).label("second"),
        )
        .group_by(bought.c.customer, bought.c.first)
        .subquery()
    )
    month = cast(func.date_trunc("month", people.c.first), Date).label("month")
    wait = people.c.second - people.c.first
    rows = db.execute(
        select(
            month,
            func.count().label("customers"),
            func.max(people.c.first).label("newest"),
            *(func.count().filter(wait <= window).label(f"in_{window}") for window in WINDOWS),
        )
        .group_by(month)
        .order_by(month.desc())
        .limit(COHORTS)
    ).all()
    return [
        Cohort(
            month=row.month,
            customers=row.customers,
            came_back=[
                ratio(getattr(row, f"in_{window}"), row.customers)
                if row.newest + timedelta(days=window) <= until
                else None
                for window in WINDOWS
            ],
        )
        for row in rows
    ]


# --- One customer --------------------------------------------------------------------


@dataclass(frozen=True)
class Person:
    orders: int
    purchases: int
    first_purchase: date | None
    last_purchase: date | None
    revenue: Decimal


def person(
    db: Session, organisation: Organisation, data: Period, until: date, customer: str
) -> Person:
    """Also for somebody who only returned things, and so is in no segment."""
    orders = _orders(organisation, Period(data.start, until), SalesFilter(customer=customer))
    bought = orders.c.amount > 0
    return Person(
        *db.execute(
            select(
                func.count(orders.c.order_ref),
                func.count().filter(bought),
                func.min(orders.c.day).filter(bought),
                func.max(orders.c.day).filter(bought),
                func.coalesce(func.sum(orders.c.amount), Decimal(0)),
            )
        ).one()
    )


@dataclass(frozen=True)
class Scores:
    recency: int
    frequency: int
    value: int
    segment: SegmentKey
    limits: Limits


def scores_of(
    db: Session, organisation: Organisation, data: Period, until: date, customer: str
) -> Scores | None:
    rule = limits(db, organisation, data, until)
    scored = _scored(organisation, data, until, rule)
    row = db.execute(select(scored).where(scored.c.customer == customer)).first()
    if row is None:
        return None
    return Scores(row.recency, row.frequency, row.value, row.segment, rule)
