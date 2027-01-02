"""The one place where sales figures are defined.

Every screen, report and assistant answer calls these functions. All of them
read the same set of lines, built by `_facts`, so they cannot disagree.
"""

import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import (
    ColumnElement,
    Date,
    Row,
    Select,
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
from app.core.models import CustomerOrder, OrderLine, Organisation, Product, Upload
from app.core.numbers import money_per, ratio
from app.imports.doubts import costs_fit
from app.metrics.figure import (
    Exclusion,
    Figure,
    PeriodOut,
    Provenance,
    SourceUpload,
    compare,
)
from app.metrics.period import Period

NOT_RECORDED = ""  # filter value for rows where the field is empty
# Orders that their file gives in one row. They are stored without a quantity.
WITHOUT_PRODUCTS = "Orders that were uploaded without products"
UPLOAD_PRODUCTS = (
    "These orders were uploaded without products. Upload sales with products to see this."
)

DEFINITIONS = {
    "revenue": (
        "Sum of line amounts, after discounts. Returns count as negative. If a file has no line "
        "amounts, each is quantity times unit price. If it has one row for each order, that "
        "amount counts. Cancelled orders, and orders with a status you said is not a sale, are "
        "left out."
    ),
    "orders": (
        "Number of different order IDs. A sale from a file without order IDs counts as one order."
    ),
    "average_order_value": "Revenue divided by orders.",
    "gross_profit": (
        "Revenue minus cost, for lines that have a cost. The cost on the sales line is used "
        "first, then the cost in your Products upload. A cost for one unit is multiplied by the "
        "quantity."
    ),
    "gross_margin": "Gross profit divided by revenue, for lines that have a cost.",
    "discount_rate": (
        "Discounts divided by what the goods would have cost without them. Returned lines are left "
        "out. A line with no discount recorded counts as sold without one."
    ),
}


@dataclass(frozen=True)
class SalesFilter:
    product: str | None = None
    category: str | None = None
    region: str | None = None
    channel: str | None = None
    campaign: str | None = None
    salesperson: str | None = None
    payment_method: str | None = None
    customer_type: str | None = None
    customer: str | None = None
    # Leaves out orders without products, for figures that are about products.
    with_products: bool = False

    @property
    def by_line(self) -> bool:
        """Whether this is about products, so that it cannot speak of whole orders."""
        return self.with_products or self.product is not None or self.category is not None


@dataclass(frozen=True)
class Totals:
    revenue: Decimal
    orders: int
    lines: int
    # Those of the lines that stand for an order without products.
    whole_orders: int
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

    @property
    def record_name(self) -> str:
        if not self.whole_orders:
            return "order lines"
        if self.whole_orders == self.lines:
            return "whole orders"
        return "order lines and whole orders"


def _counted(organisation: Organisation) -> tuple[ColumnElement[bool], ...]:
    return (
        CustomerOrder.organisation_id == organisation.id,
        CustomerOrder.is_current,
        CustomerOrder.currency == organisation.currency,
        CustomerOrder.cancelled_on.is_(None),
        select(OrderLine.id)
        .where(
            OrderLine.organisation_id == organisation.id,
            OrderLine.order_ref == CustomerOrder.order_ref,
            OrderLine.is_current,
            OrderLine.counts,
        )
        .exists(),
    )


def data_range(db: Session, organisation: Organisation) -> Period | None:
    """First and last date with an order that counts, in the company's currency."""
    # Two short walks along the index on the date. min() and max() would have to
    # look at the lines of every order.
    day = CustomerOrder.order_date
    first, last = (
        db.scalar(select(day).where(*_counted(organisation)).order_by(order).limit(1))
        for order in (day.asc(), day.desc())
    )
    return Period(first, last) if first else None


def _matches(column: Any, wanted: str | None) -> list[Any]:
    if wanted is None:
        return []
    return [column.is_(None) if wanted == NOT_RECORDED else column == wanted]


def line_cost(currency: Any) -> tuple[ColumnElement, ColumnElement]:
    """What one unit of a line cost, and the products file that says so.

    A cost on the sales line wins, also one for the whole line, and then there is
    no cost of one unit. Otherwise the cost of the product counts, if it is in the
    same currency.
    """
    product_cost = case(
        (and_(OrderLine.total_cost.is_(None), Product.currency == currency), Product.unit_cost)
    )
    from_products = and_(OrderLine.unit_cost.is_(None), product_cost.is_not(None))
    return (
        func.coalesce(OrderLine.unit_cost, product_cost),
        case((from_products, Product.upload_id)),
    )


# The name in the Products upload is the one to go by. The category is that of the
# sale if the file says it, because a product can be sold in two of them.
PRODUCT_NAME = func.coalesce(Product.name, OrderLine.product_name)
CATEGORY = func.coalesce(OrderLine.category, Product.category)


def _facts(
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    *,
    other_currencies: bool = False,
    not_sales: bool = False,
) -> Select:
    """One row per current order line in the period, with its order and product.
    Two arguments give the lines that every figure leaves out instead."""
    own_currency = CustomerOrder.currency == organisation.currency
    # The date is checked too: a line can come from a file from before it.
    is_sale = and_(OrderLine.counts, CustomerOrder.cancelled_on.is_(None))
    unit_cost, cost_upload_id = line_cost(organisation.currency)
    return (
        select(
            OrderLine.order_ref,
            OrderLine.quantity,
            OrderLine.amount,
            OrderLine.discount,
            OrderLine.upload_id.label("upload_id"),
            CustomerOrder.upload_id.label("order_upload_id"),
            func.coalesce(OrderLine.total_cost, OrderLine.quantity * unit_cost).label("cost"),
            cost_upload_id.label("cost_upload_id"),
            case((OrderLine.category.is_(None), Product.upload_id)).label("product_upload_id"),
            CustomerOrder.order_date,
            CustomerOrder.customer_ref,
            CustomerOrder.region,
            CustomerOrder.channel,
            CustomerOrder.campaign,
            OrderLine.salesperson,
            OrderLine.payment_method,
            OrderLine.customer_type,
            OrderLine.product_ref.label("product"),
            PRODUCT_NAME.label("product_name"),
            CATEGORY.label("category"),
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
            ~is_sale if not_sales else is_sale,
            *([OrderLine.quantity.is_not(None)] if filters.by_line else []),
            *_matches(OrderLine.product_ref, filters.product),
            *_matches(CATEGORY, filters.category),
            *_matches(CustomerOrder.region, filters.region),
            *_matches(CustomerOrder.channel, filters.channel),
            *_matches(CustomerOrder.campaign, filters.campaign),
            *_matches(OrderLine.salesperson, filters.salesperson),
            *_matches(OrderLine.payment_method, filters.payment_method),
            *_matches(OrderLine.customer_type, filters.customer_type),
            *_matches(CustomerOrder.customer_ref, filters.customer),
        )
    )


def paged(
    db: Session, query: Select, order: Sequence[ColumnElement], limit: int, offset: int
) -> tuple[int, Sequence[Row]]:
    """One page of rows, and how many rows there are in all. A page past the end
    has no row that could carry that number, so it is counted on its own."""
    rows = db.execute(
        query.add_columns(func.count().over().label("found"))
        .order_by(*order)
        .limit(limit)
        .offset(offset)
    ).all()
    if rows:
        return rows[0].found, rows
    return (db.scalar(select(func.count()).select_from(query.subquery())) if offset else 0), rows


def _measures(facts: Any) -> dict[str, Any]:
    has_cost = facts.c.cost.is_not(None)
    zero = Decimal(0)
    return {
        "revenue": func.coalesce(func.sum(facts.c.amount), zero),
        "orders": func.count(distinct(facts.c.order_ref)),
        "lines": func.count(),
        "whole_orders": func.count().filter(facts.c.quantity.is_(None)),
        "covered_lines": func.count(facts.c.cost),
        "covered_revenue": func.coalesce(func.sum(facts.c.amount).filter(has_cost), zero),
        "gross_profit": func.coalesce(
            func.sum(facts.c.amount - facts.c.cost).filter(has_cost), zero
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
        whole_orders=row.whole_orders,
        covered_lines=row.covered_lines,
        covered_revenue=row.covered_revenue,
        gross_profit=row.gross_profit,
        line_uploads=frozenset([*(row.upload_id or []), *(row.order_upload_id or [])]),
        cost_uploads=frozenset(row.cost_upload_id or []),
        product_uploads=frozenset(row.product_upload_id or []),
    )


# --- Figures ------------------------------------------------------------------

_NO_SALES = "Upload your sales to see this."
SKIPPED = "Rows skipped when these files were imported (any date)"
_COSTS_DIFFER = "Some sales have no unit cost, so the two periods are not comparable."
PRODUCTS_DIFFER = (
    "Some orders were uploaded without products, so the two periods are not comparable."
)
_NO_COST = "None of these sales has a unit cost. Add costs to your Products or Sales upload."


@dataclass(frozen=True)
class _Metric:
    key: str
    label: str
    unit: Literal["money", "count", "ratio"]
    # Returns the value, or the reason there is none.
    read: Callable[[Totals], Decimal | str]
    needs_costs: bool = False


def _no_cost(found: Totals) -> str:
    return UPLOAD_PRODUCTS if found.whole_orders == found.lines else _NO_COST


def _read_profit(found: Totals) -> Decimal | str:
    return found.gross_profit if found.covered_lines else _no_cost(found)


def _read_margin(found: Totals) -> Decimal | str:
    if not found.covered_lines:
        return _no_cost(found)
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


def source_uploads(db: Session, ids: frozenset[uuid.UUID]) -> tuple[list[SourceUpload], int]:
    """The uploads behind a figure, and how many of their rows were skipped."""
    if not ids:
        return [], 0
    uploads = db.scalars(select(Upload).where(Upload.id.in_(ids)).order_by(Upload.version)).all()
    return (
        [SourceUpload.of(item) for item in uploads],
        sum(item.rejected_count or 0 for item in uploads),
    )


def whole_orders(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter
) -> int:
    """Orders without products. Any product could be in them, so a filter on one
    does not make this number smaller."""
    everything = replace(filters, product=None, category=None, with_products=False)
    facts = _facts(organisation, period, everything).where(OrderLine.quantity.is_(None))
    return db.scalar(select(func.count()).select_from(facts.subquery()))


def any_with_products(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter
) -> bool:
    """Whether some of these sales have products, and not only the one asked about."""
    others = replace(filters, product=None, category=None, with_products=True)
    return db.scalar(select(_facts(organisation, period, others).exists()))


def not_comparable(
    db: Session,
    organisation: Organisation,
    period: Period,
    other: Period,
    filters: SalesFilter,
) -> str | None:
    """Why a figure about products says nothing about growth between two periods.
    An order without products may hold any product, in either of them."""
    if not filters.by_line:
        return None
    periods = (period, other)
    unknown = any(whole_orders(db, organisation, each, filters) for each in periods)
    return PRODUCTS_DIFFER if unknown else None


def lines_left_out(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter
) -> list[Exclusion]:
    """Stored order lines that these figures do not count."""
    kinds = {
        "Order lines that do not count, because of their status or a cancellation": {
            "not_sales": True
        },
        f"Order lines in a currency other than {organisation.currency}": {"other_currencies": True},
    }
    found = []
    for reason, kind in kinds.items():
        lines = _facts(organisation, period, filters, **kind).subquery()
        if count := db.scalar(select(func.count()).select_from(lines)):
            found.append(Exclusion(reason=reason, count=count))
    if filters.by_line and (count := whole_orders(db, organisation, period, filters)):
        found.append(Exclusion(reason=WITHOUT_PRODUCTS, count=count))
    return found


def line_sources(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter | None = None
) -> tuple[list[SourceUpload], list[Exclusion]]:
    """The files behind the order lines of a period, and the rows left out."""
    filters = filters or SalesFilter()
    facts = _facts(organisation, period, filters).subquery()
    columns = [facts.c.upload_id, facts.c.order_upload_id]
    if filters.category is not None:
        columns.append(facts.c.product_upload_id)
    found = db.execute(select(*columns).distinct()).all()
    uploads, skipped = source_uploads(db, frozenset(id_ for row in found for id_ in row if id_))
    return uploads, [
        *([Exclusion(reason=SKIPPED, count=skipped)] if skipped else []),
        *lines_left_out(db, organisation, period, filters),
    ]


def _sold(facts: Any) -> ColumnElement[bool]:
    """Not returned. A whole order has no quantity, so its amount shows that."""
    return func.coalesce(facts.c.quantity > 0, facts.c.amount >= 0)


def _discount(facts: Any) -> dict[str, Any]:
    """Returns are left out: they give back a discount that was counted before."""
    sold, zero = _sold(facts), Decimal(0)
    return {
        "given": func.coalesce(func.sum(facts.c.discount).filter(sold), zero),
        "paid": func.coalesce(func.sum(facts.c.amount).filter(sold), zero),
    }


def _rate(given: Decimal, paid: Decimal) -> Decimal | None:
    return ratio(given, paid + given) if paid + given > 0 else None


def discount_rate(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter
) -> Figure:
    """Files often leave the cell empty when there was no discount. That is only
    believed when some line of the period, of any product, does have one."""
    facts = _facts(organisation, period, filters).subquery()
    alike = SalesFilter(with_products=filters.by_line)
    everything = _facts(organisation, period, alike).subquery()
    sold = _sold(facts)
    lines, returned, given, paid = db.execute(
        select(func.count().filter(sold), func.count().filter(~sold), *_discount(facts).values())
    ).one()
    recorded = db.scalar(select(func.count(everything.c.discount)).where(_sold(everything)))
    value: Decimal | None = None
    reason = needs = None
    if not lines:
        reason = "There are no orders in this period."
    elif not recorded:
        reason = "None of these sales has a discount recorded. Add discounts to your Sales upload."
        needs = "sales"
    else:
        value = _rate(given, paid)
        if value is None:
            reason = "These sales do not add up to more than zero, so a discount has no meaning."
    uploads, excluded = line_sources(db, organisation, period, filters)
    if returned:
        excluded.append(Exclusion(reason="Returned order lines", count=returned))
    return Figure(
        key="discount_rate",
        label="Discount",
        unit="ratio",
        currency=None,
        value=value,
        reason=reason,
        needs_upload=needs,
        provenance=Provenance(
            definition=DEFINITIONS["discount_rate"],
            period=PeriodOut(start=period.start, end=period.end),
            records_used=lines,
            record_name="order lines",
            excluded=excluded,
            uploads=uploads,
            calculated_at=datetime.now(UTC),
        ),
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
    excluded = lines_left_out(db, organisation, period, filters)
    no_cost = found.lines - found.whole_orders - found.covered_lines
    uncosted = [
        Exclusion(reason=reason, count=count)
        for reason, count in (
            ("Order lines with no unit cost", no_cost),
            (WITHOUT_PRODUCTS, found.whole_orders),
        )
        if count
    ]

    earlier: list[tuple[str, Period, Totals | None, str | None]] = []
    for basis, other in (("previous_period", period.previous()), ("last_year", period.last_year())):
        if other.start >= data.start:
            before = totals(db, organisation, other, filters)
            differ = not_comparable(db, organisation, period, other, filters)
            earlier.append((basis, other, before, differ))
        else:
            earlier.append((basis, other, None, None))

    figures = []
    for metric in METRICS:
        value = _value(metric, found)
        missing = isinstance(value, str)
        comparisons = [
            compare(
                metric.unit,
                value,
                basis,
                other,
                before and _value(metric, before),
                data,
                _COSTS_DIFFER
                if metric.needs_costs
                and before
                and not (found.fully_costed and before.fully_costed)
                else differ,
            )
            for basis, other, before, differ in earlier
        ]
        costs_left_out = metric.needs_costs and bool(uncosted)
        uploads, skipped = sources[metric.needs_costs]
        figures.append(
            Figure(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                currency=organisation.currency if metric.unit == "money" else None,
                value=None if missing else value,
                reason=value if missing else None,
                needs_upload={_NO_COST: "products", UPLOAD_PRODUCTS: "sales"}.get(value),
                coverage=(
                    ratio(found.covered_revenue, found.revenue)
                    if costs_left_out and not missing and found.revenue > 0
                    else None
                ),
                provenance=Provenance(
                    definition=DEFINITIONS[metric.key],
                    period=PeriodOut(start=period.start, end=period.end),
                    records_used=found.covered_lines if metric.needs_costs else found.lines,
                    record_name="order lines" if metric.needs_costs else found.record_name,
                    excluded=[
                        *([Exclusion(reason=SKIPPED, count=skipped)] if skipped else []),
                        *excluded,
                        *(uncosted if metric.needs_costs else []),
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


# From how many days up to how many. More would be hundreds of points, and fewer
# would be a single one.
POSSIBLE: dict[Grain, tuple[int, int]] = {
    "day": (1, 120),
    "week": (14, 800),
    "month": (46, 1_000_000),
}


def grains_for(period: Period) -> list[Grain]:
    return [grain for grain, (least, most) in POSSIBLE.items() if least <= period.days <= most]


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
    db: Session,
    organisation: Organisation,
    period: Period,
    data: Period,
    filters: SalesFilter,
    wanted: Grain | None = None,
) -> tuple[Grain, list[Bucket]]:
    grain = wanted if wanted in grains_for(period) else grain_for(period)
    return grain, _buckets(db, organisation, period, data, filters, grain)


def by_week(db: Session, organisation: Organisation, data: Period) -> list[Bucket]:
    """Every week of the data, by the same rules. The first and the last are full
    weeks too when they only lack weekdays on which the company does not sell."""
    weeks = _buckets(db, organisation, data, data, SalesFilter(), "week")
    order_days = select(CustomerOrder.order_date).where(*_counted(organisation)).distinct()
    sold_on = db.scalars(order_days).all()
    half_year = timedelta(weeks=26)
    at_first = {day.weekday() for day in sold_on if day <= data.start + half_year}
    lately = {day.weekday() for day in sold_on if day >= data.end - half_year}
    late_start = not at_first.isdisjoint(range(data.start.weekday()))
    early_end = not lately.isdisjoint(range(data.end.weekday() + 1, 7))

    def whole(week: Bucket) -> Bucket:
        if (week.start == data.start and late_start) or (week.end == data.end and early_end):
            return week
        monday = _bucket_start(week.start, "week")
        return replace(week, start=monday, end=monday + timedelta(days=6), partial=False)

    return [whole(week) for week in weeks]


def _buckets(
    db: Session,
    organisation: Organisation,
    period: Period,
    data: Period,
    filters: SalesFilter,
    grain: Grain,
) -> list[Bucket]:
    """Buckets add up to the period's revenue. A bucket cut short by the period
    or by the data is marked partial, so it does not look like a fall."""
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
    return buckets


# --- Breakdowns ---------------------------------------------------------------

Dimension = Literal[
    "product",
    "category",
    "region",
    "channel",
    "campaign",
    "salesperson",
    "payment_method",
    "customer_type",
]


@dataclass(frozen=True)
class Group:
    key: str | None
    name: str | None
    revenue: Decimal
    orders: int
    # None when all its orders came without products, and not complete when some did.
    quantity: Decimal | None
    quantity_complete: bool
    share: Decimal | None
    gross_profit: Decimal | None
    gross_margin: Decimal | None
    fully_costed: bool
    # On the period before. None when there is nothing to compare with.
    change: Decimal | None = None


GroupSort = Literal["revenue", "profit", "lowest_margin", "quantity"]


def about(dimension: Dimension, filters: SalesFilter) -> SalesFilter:
    """The same sales, without the orders that this cannot speak of."""
    by_line = dimension in ("product", "category")
    return replace(filters, with_products=True) if by_line else filters


def _escaped(text: str) -> str:
    """For ILIKE: % and _ in what somebody typed are ordinary characters."""
    return "".join(f"\\{letter}" if letter in "\\%_" else letter for letter in text)


def contains(text: str, *columns: Any) -> ColumnElement:
    return or_(*(column.ilike(f"%{_escaped(text)}%", escape="\\") for column in columns))


def breakdown(
    db: Session,
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    dimension: Dimension,
    limit: int,
    offset: int,
    search: str | None = None,
    sort: GroupSort = "revenue",
    data: Period | None = None,
) -> tuple[int, list[Group]]:
    """Rows without a value form their own group, so the groups always add up to
    the total. Shares are of that total, also when a search hides some groups.
    With `data`, each group gets its change on the period before. Products and
    categories leave out orders that came without products."""
    filters = about(dimension, filters)
    facts = _facts(organisation, period, filters).subquery()
    key = facts.c[dimension]
    measures = _measures(facts)
    name = func.max(facts.c.product_name) if dimension == "product" else func.max(key)
    grouped = (
        select(
            key.label("key"),
            name.label("name"),
            func.sum(facts.c.quantity).label("quantity"),
            *(column.label(label) for label, column in measures.items()),
            func.sum(measures["revenue"]).over().label("total"),
        )
        .group_by(key)
        .subquery()
    )
    margin = case(
        (grouped.c.covered_revenue > 0, grouped.c.gross_profit / grouped.c.covered_revenue)
    )
    costed = case((grouped.c.covered_lines > 0, grouped.c.gross_profit))
    order = {
        "revenue": grouped.c.revenue.desc(),
        "profit": costed.desc().nulls_last(),
        "lowest_margin": margin.asc().nulls_last(),
        "quantity": grouped.c.quantity.desc().nulls_last(),
    }[sort]
    found, rows = paged(
        db,
        select(grouped).where(
            contains(search, grouped.c.key, grouped.c.name) if search else true()
        ),
        [order, grouped.c.revenue.desc(), grouped.c.key.asc().nulls_last()],
        limit,
        offset,
    )
    before: dict[str | None, Decimal] = {}
    if data and period.previous().start >= data.start:
        earlier = _facts(organisation, period.previous(), filters).subquery()
        column = earlier.c[dimension]
        keys = [row.key for row in rows]
        before = dict(
            db.execute(
                select(column, func.sum(earlier.c.amount))
                .where(or_(column.in_(keys), column.is_(None)))
                .group_by(column)
            ).all()
        )
    groups = [
        Group(
            key=row.key,
            name=row.name or row.key,
            revenue=row.revenue,
            orders=row.orders,
            quantity=row.quantity,
            quantity_complete=not row.whole_orders,
            share=ratio(row.revenue, row.total) if row.total > 0 else None,
            gross_profit=row.gross_profit if row.covered_lines else None,
            gross_margin=(
                ratio(row.gross_profit, row.covered_revenue)
                if row.covered_lines and row.covered_revenue > 0
                else None
            ),
            fully_costed=row.covered_lines == row.lines,
            change=(
                ratio(row.revenue - before[row.key], before[row.key])
                if before.get(row.key, 0) > 0
                else None
            ),
        )
        for row in rows
    ]
    return found, groups


@dataclass(frozen=True)
class Costs:
    """How many lines have a cost, and how many of them cost more than they brought in."""

    known: int
    above: int
    do_not_fit: bool


def costs(db: Session, organisation: Organisation, period: Period) -> Costs:
    """An import asks about costs that do not fit. These can also come from a Products
    upload, or from an import that was made before there was such a question."""
    facts = _facts(organisation, period, SalesFilter()).subquery()
    sold = and_(_sold(facts), facts.c.cost > 0)
    known, above, cost, paid = db.execute(
        select(
            func.count().filter(sold),
            func.count().filter(and_(sold, facts.c.cost > facts.c.amount)),
            func.coalesce(func.sum(facts.c.cost).filter(sold), 0),
            func.coalesce(func.sum(facts.c.amount).filter(sold), 0),
        )
    ).one()
    return Costs(known, above, not costs_fit(known, above, cost, paid))


@dataclass(frozen=True)
class Loss:
    key: str
    name: str
    discount_rate: Decimal | None


def losses(
    db: Session,
    organisation: Organisation,
    period: Period,
    dimension: Dimension,
    least_orders: int,
) -> list[Loss]:
    """What was sold for less than it cost, the largest loss first. Only where the
    cost of every line is known, or the missing ones could turn it into a profit."""
    facts = _facts(organisation, period, SalesFilter()).subquery()
    key, measures, discount = facts.c[dimension], _measures(facts), _discount(facts)
    name = func.max(facts.c.product_name) if dimension == "product" else func.max(key)
    rows = db.execute(
        select(key.label("key"), name.label("name"), discount["given"], discount["paid"])
        .where(key.is_not(None))
        .group_by(key)
        .having(
            measures["gross_profit"] < 0,
            measures["covered_revenue"] > 0,
            measures["covered_lines"] == measures["lines"],
            measures["orders"] >= least_orders,
        )
        .order_by(measures["gross_profit"], key)
    )
    return [Loss(key, name or key, _rate(given, paid)) for key, name, given, paid in rows]


def filter_values(
    db: Session, organisation: Organisation, data: Period, dimension: Dimension
) -> list[str | None]:
    facts = _facts(organisation, data, about(dimension, SalesFilter())).subquery()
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
    # None for an order without products.
    lines: int | None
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
    found, rows = paged(
        db,
        select(
            *keys, func.count(facts.c.quantity).label("lines"), revenue.label("revenue")
        ).group_by(*keys),
        order_by,
        limit,
        offset,
    )
    return found, [
        OrderRow(
            order_id=row.order_ref,
            order_date=row.order_date,
            customer_id=row.customer_ref,
            region=row.region,
            channel=row.channel,
            lines=row.lines or None,
            revenue=row.revenue,
        )
        for row in rows
    ]
