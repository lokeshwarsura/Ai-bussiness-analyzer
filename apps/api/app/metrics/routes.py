"""Sales figures over HTTP. No calculation happens in this file."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, select
from sqlalchemy.orm import aliased

from app.core.models import CustomerOrder, OrderLine, Product, Upload
from app.core.numbers import ExactDecimal
from app.metrics import sales
from app.metrics.attention import AttentionItem, attention
from app.metrics.figure import Figure, PeriodOut, Provenance, SourceUpload
from app.metrics.period import Period, Preset, resolve
from app.metrics.remembered import remembered
from app.metrics.sales import CATEGORY, PRODUCT_NAME, Dimension, Grain, GroupSort, SalesFilter
from app.metrics.splits import LISTS, splits
from app.organisations.context import OrgContext, Viewer

router = APIRouter(prefix="/organisations/{organisation_id}/metrics", tags=["metrics"])

# Imports accept no date before 1970. A year outside this is a typing mistake.
FIRST_DAY, LAST_DAY = date(1970, 1, 1), date(2100, 12, 31)

_FilterValue = Annotated[str | None, Query(max_length=200)]


@dataclass(frozen=True)
class Dates:
    context: OrgContext
    data: Period | None
    period: Period | None


@dataclass(frozen=True)
class Scope(Dates):
    filters: SalesFilter


def dates(
    context: Viewer,
    preset: Preset = "last_12_months",
    start: date | None = None,
    end: date | None = None,
) -> Dates:
    data = sales.data_range(context.db, context.organisation)
    return choose(context, data, preset, start, end)


def choose(
    context: OrgContext,
    data: Period | None,
    preset: Preset,
    start: date | None,
    end: date | None,
) -> Dates:
    """The chosen dates, for data that covers the given days."""
    period = None
    if data:
        try:
            period = resolve(
                preset, data, context.organisation.financial_year_start_month, start, end
            )
        except ValueError as problem:
            raise HTTPException(422, str(problem)) from None
        if preset == "custom" and (period.start < FIRST_DAY or period.end > LAST_DAY):
            raise HTTPException(422, "Choose dates between 1970 and 2100.")
    return Dates(context, data, period)


InDates = Annotated[Dates, Depends(dates)]


def scope(
    chosen: InDates,
    product: _FilterValue = None,
    category: _FilterValue = None,
    region: _FilterValue = None,
    channel: _FilterValue = None,
    campaign: _FilterValue = None,
    salesperson: _FilterValue = None,
    payment_method: _FilterValue = None,
    customer_type: _FilterValue = None,
    customer: _FilterValue = None,
) -> Scope:
    """An empty filter value means "not recorded"."""
    filters = SalesFilter(
        product=product,
        category=category,
        region=region,
        channel=channel,
        campaign=campaign,
        salesperson=salesperson,
        payment_method=payment_method,
        customer_type=customer_type,
        customer=customer,
    )
    return Scope(chosen.context, chosen.data, chosen.period, filters)


InScope = Annotated[Scope, Depends(scope)]


class Summary(BaseModel):
    currency: str
    data: PeriodOut | None
    period: PeriodOut | None
    figures: list[Figure]


class BucketOut(BaseModel):
    start: date
    end: date
    revenue: ExactDecimal
    orders: int
    partial: bool


class OverTime(BaseModel):
    currency: str
    grain: Grain | None
    grains: list[Grain] = Field(default_factory=list)
    """Which steps can be asked for. Another one gives the usual step instead."""
    buckets: list[BucketOut]
    whole_orders: int = 0
    """Orders without products, which a chart of one product or category leaves out."""


class GroupOut(BaseModel):
    key: str | None
    name: str | None
    revenue: ExactDecimal
    orders: int
    quantity: ExactDecimal | None
    quantity_complete: bool
    """False when some of its orders came without products."""
    share: ExactDecimal | None
    gross_profit: ExactDecimal | None
    gross_margin: ExactDecimal | None
    fully_costed: bool
    change: ExactDecimal | None
    """On the period before. Empty when there is nothing to compare with."""


class Breakdown(BaseModel):
    currency: str
    dimension: Dimension
    total: int
    groups: list[GroupOut]
    whole_orders: int = 0
    """Orders without products, which a table of products or categories leaves out."""
    provenance: Provenance | None = None
    """What the table counts, when that is not the same as the revenue figure."""
    not_comparable: str | None = None
    """Why no group has a change on the period before."""
    reason: str | None
    needs_upload: str | None


class PartOut(BaseModel):
    key: str | None
    revenue: ExactDecimal
    orders: int
    share: ExactDecimal | None


class OthersOut(BaseModel):
    groups: int
    revenue: ExactDecimal
    share: ExactDecimal | None


class WholeOut(BaseModel):
    orders: int
    revenue: ExactDecimal
    share: ExactDecimal | None


class SplitOut(BaseModel):
    dimension: Dimension
    groups: list[PartOut]
    others: OthersOut | None
    """The groups that are not listed, added up."""
    without_products: WholeOut | None
    """Orders that were uploaded without products, which have no category."""
    total: ExactDecimal


class Splits(BaseModel):
    currency: str
    splits: list[SplitOut]
    not_recorded: list[Dimension]
    """What no sale of this period says anything about."""


class OrderOut(BaseModel):
    order_id: str
    order_date: date
    customer_id: str | None
    region: str | None
    channel: str | None
    lines: int | None
    """Empty for an order that was uploaded without products."""
    revenue: ExactDecimal


class Orders(BaseModel):
    currency: str
    total: int
    orders: list[OrderOut]


class LineOut(BaseModel):
    line_number: str | None
    product: str | None
    product_name: str | None
    category: str | None
    quantity: ExactDecimal | None
    amount: ExactDecimal | None
    status: str | None
    counts: bool
    """False for a cancelled line, or one whose status is not a sale."""
    unit_cost: ExactDecimal | None
    total_cost: ExactDecimal | None
    """The cost of the whole line, where the file gives that and not a unit cost."""
    cost_from: SourceUpload | None
    """The products file the cost comes from, if it is not in the sales file."""
    discount: ExactDecimal | None
    upload_id: uuid.UUID
    filename: str
    version: int
    row_number: int


class OrderDetail(BaseModel):
    order_id: str
    order_date: date
    customer_id: str | None
    region: str | None
    channel: str | None
    campaign: str | None
    salesperson: list[str]
    """Of its lines. Two people can share an order."""
    payment_method: list[str]
    customer_type: list[str]
    currency: str
    cancelled_on: date | None
    revenue: ExactDecimal
    whole: bool
    """Whether it was uploaded as one row, without products. That row is its only line."""
    lines: list[LineOut]


class FilterOptions(BaseModel):
    category: list[str | None]
    region: list[str | None]
    channel: list[str | None]
    campaign: list[str | None]
    salesperson: list[str | None]
    payment_method: list[str | None]
    customer_type: list[str | None]


def period_out(period: Period | None) -> PeriodOut | None:
    return PeriodOut(start=period.start, end=period.end) if period else None


@remembered(router, "/summary")
def read_summary(scope: InScope) -> Summary:
    context = scope.context
    return Summary(
        currency=context.organisation.currency,
        data=period_out(scope.data),
        period=period_out(scope.period),
        figures=sales.summary(
            context.db, context.organisation, scope.period, scope.data, scope.filters
        ),
    )


@remembered(router, "/over-time")
def read_over_time(scope: InScope, grain: Grain | None = None) -> OverTime:
    context = scope.context
    currency = context.organisation.currency
    if scope.period is None or scope.data is None:
        return OverTime(currency=currency, grain=None, buckets=[])
    used, buckets = sales.over_time(
        context.db, context.organisation, scope.period, scope.data, scope.filters, grain
    )
    return OverTime(
        currency=currency,
        grain=used,
        grains=sales.grains_for(scope.period),
        buckets=[BucketOut.model_validate(item, from_attributes=True) for item in buckets],
        whole_orders=(
            sales.whole_orders(context.db, context.organisation, scope.period, scope.filters)
            if scope.filters.by_line
            else 0
        ),
    )


_NOTHING_RECORDED = {
    "product": ("Your sales files have no product column.", "sales"),
    "category": ("Add categories to your Sales or Products upload to see this.", "products"),
    "region": ("Your sales files have no region column.", "sales"),
    "channel": ("Your sales files have no channel column.", "sales"),
    "campaign": ("Your sales files have no campaign column.", "sales"),
    "salesperson": ("Your sales files have no column for the salesperson.", "sales"),
    "payment_method": ("Your sales files have no column for the payment method.", "sales"),
    "customer_type": ("Your sales files have no column for the customer type.", "sales"),
}


@remembered(router, "/breakdown/{dimension}")
def read_breakdown(
    dimension: Dimension,
    scope: InScope,
    limit: Annotated[int, Query(ge=1, le=200)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
    search: Annotated[str | None, Query(max_length=200)] = None,
    sort: GroupSort = "revenue",
) -> Breakdown:
    context = scope.context
    currency = context.organisation.currency
    if scope.period is None:
        return Breakdown(
            currency=currency,
            dimension=dimension,
            total=0,
            groups=[],
            reason="Upload your sales to see this.",
            needs_upload="sales",
        )
    chosen = (context.db, context.organisation, scope.period)
    filters = sales.about(dimension, scope.filters)
    before = scope.period.previous()
    differ = None
    if before.start >= scope.data.start:
        differ = sales.not_comparable(*chosen, before, filters)
    total, groups = sales.breakdown(
        *chosen, filters, dimension, limit, offset, search, sort, None if differ else scope.data
    )
    reason = needs = None
    wanted = getattr(scope.filters, dimension)
    whole = sales.whole_orders(*chosen, filters) if filters.by_line else 0
    if not groups and offset == 0 and search:
        reason = f"No {dimension.replace('_', ' ')} matches “{search}” in this period."
    elif not groups and offset == 0 and whole and not sales.any_with_products(*chosen, filters):
        reason, needs = sales.UPLOAD_PRODUCTS, "sales"
    elif not groups and offset == 0:
        reason = "There are no orders in this period."
    elif total == 1 and offset == 0 and groups[0].key is None and wanted is None:
        reason, needs = _NOTHING_RECORDED[dimension]
        groups = []
    return Breakdown(
        currency=currency,
        dimension=dimension,
        total=total,
        groups=[GroupOut.model_validate(item, from_attributes=True) for item in groups],
        whole_orders=whole,
        # Without earlier data, so that it does not compare anything.
        provenance=(
            sales.summary(*chosen, scope.period, filters)[0].provenance
            if whole and groups
            else None
        ),
        not_comparable=differ if groups else None,
        reason=reason,
        needs_upload=needs,
    )


@remembered(router, "/splits")
def read_splits(scope: InScope, limit: Annotated[int, Query(ge=1, le=25)] = 5) -> Splits:
    context = scope.context
    found, missing = [], []
    if scope.period:
        found, missing = splits(
            context.db, context.organisation, scope.period, scope.filters, limit
        )
    return Splits(
        currency=context.organisation.currency,
        splits=[SplitOut.model_validate(item, from_attributes=True) for item in found],
        not_recorded=missing,
    )


@remembered(router, "/filters")
def read_filters(scope: InScope) -> FilterOptions:
    context = scope.context
    if scope.data is None:
        return FilterOptions.model_validate({name: [] for name in LISTS})
    options = {
        name: sales.filter_values(context.db, context.organisation, scope.data, name)
        for name in LISTS
    }
    return FilterOptions(
        **{name: [] if values == [None] else values for name, values in options.items()}
    )


@remembered(router, "/orders")
def read_orders(
    scope: InScope,
    sort: Literal["newest", "largest"] = "newest",
    limit: Annotated[int, Query(ge=1, le=200)] = 25,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Orders:
    context = scope.context
    total, rows = 0, []
    if scope.period:
        total, rows = sales.orders(
            context.db, context.organisation, scope.period, scope.filters, sort, limit, offset
        )
    return Orders(
        currency=context.organisation.currency,
        total=total,
        orders=[OrderOut.model_validate(row, from_attributes=True) for row in rows],
    )


@router.get("/order")
def read_order(context: Viewer, order_id: Annotated[str, Query(max_length=200)]) -> OrderDetail:
    """One order, each line with the file and row it came from."""
    db, organisation_id = context.db, context.organisation.id
    order = db.scalars(
        select(CustomerOrder).where(
            CustomerOrder.organisation_id == organisation_id,
            CustomerOrder.is_current,
            CustomerOrder.order_ref == order_id,
        )
    ).first()
    if order is None:
        raise HTTPException(404, "There is no such order.")
    cost, cost_upload_id = sales.line_cost(order.currency)
    cost_upload = aliased(Upload)
    rows = db.execute(
        select(OrderLine, PRODUCT_NAME, Upload, cost, cost_upload, CATEGORY)
        .join(Upload, Upload.id == OrderLine.upload_id)
        .outerjoin(
            Product,
            and_(
                Product.organisation_id == OrderLine.organisation_id,
                Product.product_ref == OrderLine.product_ref,
                Product.is_current,
            ),
        )
        .outerjoin(cost_upload, cost_upload.id == cost_upload_id)
        .where(
            OrderLine.organisation_id == organisation_id,
            OrderLine.is_current,
            OrderLine.order_ref == order_id,
        )
        .order_by(Upload.version, OrderLine.row_number)
    ).all()

    def counts(line: OrderLine) -> bool:
        return line.counts and order.cancelled_on is None

    def said(name: str) -> list[str]:
        return sorted({value for line, *_ in rows if (value := getattr(line, name))})

    return OrderDetail(
        order_id=order.order_ref,
        order_date=order.order_date,
        customer_id=order.customer_ref,
        region=order.region,
        channel=order.channel,
        campaign=order.campaign,
        salesperson=said("salesperson"),
        payment_method=said("payment_method"),
        customer_type=said("customer_type"),
        currency=order.currency,
        cancelled_on=order.cancelled_on,
        revenue=sum((line.amount for line, *_ in rows if counts(line)), Decimal(0)),
        whole=any(line.quantity is None for line, *_ in rows),
        lines=[
            LineOut(
                line_number=line.line_number,
                product=line.product_ref,
                product_name=name,
                category=category,
                quantity=line.quantity,
                amount=line.amount,
                status=line.status,
                counts=counts(line),
                unit_cost=unit_cost,
                total_cost=line.total_cost,
                cost_from=cost_file and SourceUpload.of(cost_file),
                discount=line.discount,
                upload_id=file.id,
                filename=file.filename,
                version=file.version,
                row_number=line.row_number,
            )
            for line, name, file, unit_cost, cost_file, category in rows
        ],
    )


@remembered(router, "/attention")
def read_attention(scope: InScope) -> list[AttentionItem]:
    if scope.period is None:
        return []
    return attention(scope.context.db, scope.context.organisation, scope.period)
