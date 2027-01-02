"""The one place where sales figures are defined.

Every screen, report and assistant answer calls these functions. All of them
read the same set of lines, built by `_facts`, so they cannot disagree.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Any, Literal

from sqlalchemy import ColumnElement, Date, Select, and_, case, cast, distinct, func, select
from sqlalchemy.orm import Session

from app.analytics.minimums import MINIMUMS
from app.core.models import CustomerOrder, OrderLine, Organisation, Product, Upload
from app.metrics.figure import (
    Comparison,
    Exclusion,
    Figure,
    PeriodOut,
    Provenance,
    SourceUpload,
)
from app.metrics.period import Period

NOT_RECORDED = ""  # filter value for rows where the field is empty

DEFINITIONS = {
    "revenue": "Sum of line amounts, after discounts. Returns count as negative.",
    "orders": "Number of different order IDs.",
    "average_order_value": "Revenue divided by orders.",
    "gross_profit": (
        "Revenue minus quantity times unit cost, for lines that have a cost. The cost on the "
        "sales line is used first, then the cost in your Products upload."
    ),
    "gross_margin": "Gross profit divided by revenue, for lines that have a cost.",
}


@dataclass(frozen=True)
class SalesFilter:
    product: str | None = None
    category: str | None = None
    region: str | None = None
    channel: str | None = None
    campaign: str | None = None

    @property
    def active(self) -> bool:
        return any(getattr(self, item.name) is not None for item in fields(self))


@dataclass(frozen=True)
class Totals:
    revenue: Decimal
    orders: int
    lines: int
    covered_lines: int
    covered_revenue: Decimal
    gross_profit: Decimal
    # The files behind the lines, their costs, and their products' categories.
    line_uploads: frozenset[uuid.UUID]
    cost_uploads: frozenset[uuid.UUID]
    product_uploads: frozenset[uuid.UUID]

    @property
    def fully_costed(self) -> bool:
        return self.covered_lines == self.lines


def data_range(db: Session, organisation: Organisation) -> Period | None:
    """First and last order date, in the company's currency."""
    first, last = db.execute(
        select(func.min(CustomerOrder.order_date), func.max(CustomerOrder.order_date)).where(
            CustomerOrder.organisation_id == organisation.id,
            CustomerOrder.is_current,
            CustomerOrder.currency == organisation.currency,
        )
    ).one()
    return Period(first, last) if first else None


def _matches(column: Any, wanted: str | None) -> list[Any]:
    if wanted is None:
        return []
    return [column.is_(None) if wanted == NOT_RECORDED else column == wanted]


def line_cost(currency: Any) -> tuple[ColumnElement, ColumnElement]:
    """What one unit of a line cost, and the products file that says so.

    A cost on the sales line wins. Otherwise the cost of the product counts, if
    it is in the same currency.
    """
    product_cost = case((Product.currency == currency, Product.unit_cost))
    from_products = and_(OrderLine.unit_cost.is_(None), product_cost.is_not(None))
    return (
        func.coalesce(OrderLine.unit_cost, product_cost),
        case((from_products, Product.upload_id)),
    )


def _facts(
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    *,
    other_currencies: bool = False,
) -> Select:
    """One row per current order line in the period, with its order and product."""
    own_currency = CustomerOrder.currency == organisation.currency
    cost, cost_upload_id = line_cost(organisation.currency)
    return (
        select(
            OrderLine.order_ref,
            OrderLine.quantity,
            OrderLine.amount,
            OrderLine.upload_id.label("upload_id"),
            CustomerOrder.upload_id.label("order_upload_id"),
            cost.label("unit_cost"),
            cost_upload_id.label("cost_upload_id"),
            Product.upload_id.label("product_upload_id"),
            CustomerOrder.order_date,
            CustomerOrder.customer_ref,
            CustomerOrder.region,
            CustomerOrder.channel,
            CustomerOrder.campaign,
            OrderLine.product_ref.label("product"),
            Product.name.label("product_name"),
            Product.category,
        )
        .join(
            CustomerOrder,
            and_(
                CustomerOrder.organisation_id == OrderLine.organisation_id,
                CustomerOrder.order_ref == OrderLine.order_ref,
                CustomerOrder.is_current,
            ),
        )
        .outerjoin(
            Product,
            and_(
                Product.organisation_id == OrderLine.organisation_id,
                Product.product_ref == OrderLine.product_ref,
                Product.is_current,
            ),
        )
        .where(
            OrderLine.organisation_id == organisation.id,
            OrderLine.is_current,
            CustomerOrder.order_date.between(period.start, period.end),
            ~own_currency if other_currencies else own_currency,
            *_matches(OrderLine.product_ref, filters.product),
            *_matches(Product.category, filters.category),
            *_matches(CustomerOrder.region, filters.region),
            *_matches(CustomerOrder.channel, filters.channel),
            *_matches(CustomerOrder.campaign, filters.campaign),
        )
    )


def _measures(facts: Any) -> dict[str, Any]:
    has_cost = facts.c.unit_cost.is_not(None)
    zero = Decimal(0)
    return {
        "revenue": func.coalesce(func.sum(facts.c.amount), zero),
        "orders": func.count(distinct(facts.c.order_ref)),
        "lines": func.count(),
        "covered_lines": func.count(facts.c.unit_cost),
        "covered_revenue": func.coalesce(func.sum(facts.c.amount).filter(has_cost), zero),
        "gross_profit": func.coalesce(
            func.sum(facts.c.amount - facts.c.quantity * facts.c.unit_cost).filter(has_cost), zero
        ),
    }


_UPLOADS = ("upload_id", "order_upload_id", "cost_upload_id", "product_upload_id")


def totals(db: Session, organisation: Organisation, period: Period, filters: SalesFilter) -> Totals:
    facts = _facts(organisation, period, filters).subquery()
    row = db.execute(
        select(
            *(column.label(name) for name, column in _measures(facts).items()),
            *(
                func.array_remove(func.array_agg(distinct(facts.c[column])), None).label(column)
                for column in _UPLOADS
            ),
        )
    ).one()
    return Totals(
        revenue=row.revenue,
        orders=row.orders,
        lines=row.lines,
        covered_lines=row.covered_lines,
        covered_revenue=row.covered_revenue,
        gross_profit=row.gross_profit,
        line_uploads=frozenset([*(row.upload_id or []), *(row.order_upload_id or [])]),
        cost_uploads=frozenset(row.cost_upload_id or []),
        product_uploads=frozenset(row.product_upload_id or []),
    )


def _divide(top: Decimal, bottom: Decimal | int, places: str) -> Decimal:
    return (top / bottom).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def money_per(top: Decimal, bottom: Decimal | int) -> Decimal:
    return _divide(top, bottom, "0.0001")


def ratio(top: Decimal, bottom: Decimal | int) -> Decimal:
    return _divide(top, bottom, "0.000001")


# --- Figures ------------------------------------------------------------------

_NO_SALES = "Upload your sales to see this."
_SKIPPED = "Rows skipped when these files were imported (any date)"
_NO_COST = "None of these sales has a unit cost. Add costs to your Products or Sales upload."


@dataclass(frozen=True)
class _Metric:
    key: str
    label: str
    unit: Literal["money", "count", "ratio"]
    # Returns the value, or the reason there is none.
    read: Callable[[Totals], Decimal | str]
    needs_costs: bool = False


def _read_profit(found: Totals) -> Decimal | str:
    return found.gross_profit if found.covered_lines else _NO_COST


def _read_margin(found: Totals) -> Decimal | str:
    if not found.covered_lines:
        return _NO_COST
    if found.covered_revenue <= 0:
        return "Revenue for these sales is not above zero, so a margin has no meaning."
    return ratio(found.gross_profit, found.covered_revenue)


METRICS = (
    _Metric("revenue", "Revenue", "money", lambda found: found.revenue),
    _Metric("orders", "Orders", "count", lambda found: Decimal(found.orders)),
    _Metric(
        "average_order_value",
        "Average order value",
        "money",
        lambda found: money_per(found.revenue, found.orders),
    ),
    _Metric("gross_profit", "Gross profit", "money", _read_profit, needs_costs=True),
    _Metric("gross_margin", "Gross margin", "ratio", _read_margin, needs_costs=True),
)


def _value(metric: _Metric, found: Totals) -> Decimal | str:
    if found.orders < MINIMUMS.revenue_orders:
        return "There are no orders in this period."
    return metric.read(found)


def _compare(
    metric: _Metric, now: Totals, basis: Any, period: Period, before: Totals | None, data: Period
) -> Comparison | None:
    """None when this period has no value to compare."""
    current = _value(metric, now)
    if isinstance(current, str):
        return None
    out = {"basis": basis, "period": PeriodOut(start=period.start, end=period.end)}
    if before is None:
        starts = f"{data.start.day} {data.start:%b %Y}"
        return Comparison(**out, reason=f"Your data starts on {starts}, after that period begins.")
    earlier = _value(metric, before)
    if isinstance(earlier, str):
        return Comparison(**out, reason="There is nothing to compare with in that period.")
    if metric.needs_costs and not (now.fully_costed and before.fully_costed):
        return Comparison(
            **out, reason="Some sales have no unit cost, so the two periods are not comparable."
        )
    if metric.unit == "ratio":
        return Comparison(**out, value=earlier, change=current - earlier, change_unit="points")
    if earlier <= 0:
        return Comparison(
            **out, reason="The earlier value is not above zero, so there is no growth rate."
        )
    return Comparison(**out, value=earlier, change=ratio(current - earlier, earlier))


def source_uploads(db: Session, ids: frozenset[uuid.UUID]) -> tuple[list[SourceUpload], int]:
    """The uploads behind a figure, and how many of their rows were skipped."""
    if not ids:
        return [], 0
    uploads = db.scalars(select(Upload).where(Upload.id.in_(ids)).order_by(Upload.version)).all()
    return (
        [
            SourceUpload(id=item.id, filename=item.filename, version=item.version)
            for item in uploads
        ],
        sum(item.rejected_count or 0 for item in uploads),
    )


def summary(
    db: Session,
    organisation: Organisation,
    period: Period | None,
    data: Period | None,
    filters: SalesFilter,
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
                reason=_NO_SALES,
                needs_upload="sales",
                provenance=Provenance(
                    definition=DEFINITIONS[metric.key],
                    period=None,
                    records_used=0,
                    record_name="order lines",
                    excluded=[],
                    uploads=[],
                    calculated_at=now,
                ),
            )
            for metric in METRICS
        ]

    found = totals(db, organisation, period, filters)
    used = found.line_uploads
    if filters.category is not None:
        used |= found.product_uploads
    sources = {
        needs_costs: source_uploads(db, used | found.cost_uploads if needs_costs else used)
        for needs_costs in (False, True)
    }
    foreign_facts = _facts(organisation, period, filters, other_currencies=True).subquery()
    foreign = db.scalar(select(func.count()).select_from(foreign_facts))

    excluded = []
    if foreign:
        excluded.append(
            Exclusion(
                reason=f"Order lines in a currency other than {organisation.currency}",
                count=foreign,
            )
        )
    no_cost = found.lines - found.covered_lines

    earlier: list[tuple[str, Period, Totals | None]] = []
    for basis, other in (("previous_period", period.previous()), ("last_year", period.last_year())):
        covered = other.start >= data.start
        earlier.append(
            (basis, other, totals(db, organisation, other, filters) if covered else None)
        )

    figures = []
    for metric in METRICS:
        value = _value(metric, found)
        missing = isinstance(value, str)
        comparisons = [
            _compare(metric, found, basis, other, before, data) for basis, other, before in earlier
        ]
        costs_left_out = metric.needs_costs and no_cost > 0
        uploads, skipped = sources[metric.needs_costs]
        figures.append(
            Figure(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                currency=organisation.currency if metric.unit == "money" else None,
                value=None if missing else value,
                reason=value if missing else None,
                needs_upload="products" if value == _NO_COST else None,
                coverage=(
                    ratio(found.covered_revenue, found.revenue)
                    if costs_left_out and not missing and found.revenue > 0
                    else None
                ),
                provenance=Provenance(
                    definition=DEFINITIONS[metric.key],
                    period=PeriodOut(start=period.start, end=period.end),
                    records_used=found.covered_lines if metric.needs_costs else found.lines,
                    record_name="order lines",
                    excluded=[
                        *([Exclusion(reason=_SKIPPED, count=skipped)] if skipped else []),
                        *excluded,
                        *(
                            [Exclusion(reason="Order lines with no unit cost", count=no_cost)]
                            if costs_left_out
                            else []
                        ),
                    ],
                    uploads=uploads,
                    calculated_at=now,
                ),
                comparisons=[item for item in comparisons if item],
            )
        )
    return figures


# --- Over time ----------------------------------------------------------------

Grain = Literal["day", "week", "month"]


@dataclass(frozen=True)
class Bucket:
    start: date
    end: date
    revenue: Decimal
    orders: int
    partial: bool


def grain_for(period: Period) -> Grain:
    if period.days <= 45:
        return "day"
    return "week" if period.days <= 200 else "month"


def _bucket_start(day: date, grain: Grain) -> date:
    if grain == "month":
        return day.replace(day=1)
    return day - timedelta(days=day.weekday()) if grain == "week" else day


def _next_bucket(start: date, grain: Grain) -> date:
    if grain == "month":
        return (start + timedelta(days=32)).replace(day=1)
    return start + timedelta(days=7 if grain == "week" else 1)


def over_time(
    db: Session, organisation: Organisation, period: Period, data: Period, filters: SalesFilter
) -> tuple[Grain, list[Bucket]]:
    """Buckets add up to the period's revenue. A bucket cut short by the period
    or by the data is marked partial, so it does not look like a fall."""
    grain = grain_for(period)
    facts = _facts(organisation, period, filters).subquery()
    bucket = cast(func.date_trunc(grain, facts.c.order_date), Date).label("bucket")
    measures = _measures(facts)
    found = {
        row.bucket: row
        for row in db.execute(
            select(
                bucket, measures["revenue"].label("revenue"), measures["orders"].label("orders")
            ).group_by(bucket)
        )
    }
    first, last = max(period.start, data.start), min(period.end, data.end)
    buckets = []
    start = _bucket_start(first, grain)
    while start <= last:
        following = _next_bucket(start, grain)
        end = following - timedelta(days=1)
        row = found.get(start)
        buckets.append(
            Bucket(
                start=max(start, first),
                end=min(end, last),
                revenue=row.revenue if row else Decimal(0),
                orders=row.orders if row else 0,
                partial=start < first or end > last,
            )
        )
        start = following
    return grain, buckets


# --- Breakdowns ---------------------------------------------------------------

Dimension = Literal["product", "category", "region", "channel", "campaign"]


@dataclass(frozen=True)
class Group:
    key: str | None
    name: str | None
    revenue: Decimal
    orders: int
    quantity: Decimal
    share: Decimal | None
    gross_profit: Decimal | None
    gross_margin: Decimal | None
    fully_costed: bool


def breakdown(
    db: Session,
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    dimension: Dimension,
    limit: int,
    offset: int,
) -> tuple[int, list[Group]]:
    """Groups by revenue. Rows without a value form their own group, so the
    groups always add up to the total."""
    facts = _facts(organisation, period, filters).subquery()
    key = facts.c[dimension]
    measures = _measures(facts)
    name = func.max(facts.c.product_name) if dimension == "product" else func.max(key)
    revenue = measures["revenue"]
    rows = db.execute(
        select(
            key.label("key"),
            name.label("name"),
            func.sum(facts.c.quantity).label("quantity"),
            *(column.label(label) for label, column in measures.items()),
            func.count().over().label("groups"),
            func.sum(revenue).over().label("total"),
        )
        .group_by(key)
        .order_by(revenue.desc(), key.asc().nulls_last())
        .limit(limit)
        .offset(offset)
    ).all()
    groups = [
        Group(
            key=row.key,
            name=row.name or row.key,
            revenue=row.revenue,
            orders=row.orders,
            quantity=row.quantity,
            share=ratio(row.revenue, row.total) if row.total > 0 else None,
            gross_profit=row.gross_profit if row.covered_lines else None,
            gross_margin=(
                ratio(row.gross_profit, row.covered_revenue)
                if row.covered_lines and row.covered_revenue > 0
                else None
            ),
            fully_costed=row.covered_lines == row.lines,
        )
        for row in rows
    ]
    return (rows[0].groups if rows else 0), groups


def filter_values(
    db: Session, organisation: Organisation, data: Period, dimension: Dimension
) -> list[str | None]:
    facts = _facts(organisation, data, SalesFilter()).subquery()
    column = facts.c[dimension]
    return list(
        db.scalars(select(column).distinct().order_by(column.asc().nulls_last()).limit(500))
    )


# --- Orders -------------------------------------------------------------------


@dataclass(frozen=True)
class OrderRow:
    order_id: str
    order_date: date
    customer_id: str | None
    region: str | None
    channel: str | None
    lines: int
    revenue: Decimal


def orders(
    db: Session,
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    sort: Literal["newest", "largest"],
    limit: int,
    offset: int,
) -> tuple[int, list[OrderRow]]:
    facts = _facts(organisation, period, filters).subquery()
    revenue = func.sum(facts.c.amount)
    order_by = (
        [facts.c.order_date.desc(), facts.c.order_ref]
        if sort == "newest"
        else [revenue.desc(), facts.c.order_ref]
    )
    # Every line of an order shares these facts, so grouping by them is safe.
    keys = [
        facts.c.order_ref,
        facts.c.order_date,
        facts.c.customer_ref,
        facts.c.region,
        facts.c.channel,
    ]
    rows = db.execute(
        select(
            *keys,
            func.count().label("lines"),
            revenue.label("revenue"),
            func.count().over().label("found"),
        )
        .group_by(*keys)
        .order_by(*order_by)
        .limit(limit)
        .offset(offset)
    ).all()
    return (rows[0].found if rows else 0), [
        OrderRow(
            order_id=row.order_ref,
            order_date=row.order_date,
            customer_id=row.customer_ref,
            region=row.region,
            channel=row.channel,
            lines=row.lines,
            revenue=row.revenue,
        )
        for row in rows
    ]
