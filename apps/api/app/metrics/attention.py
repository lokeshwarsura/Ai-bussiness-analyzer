"""What needs attention: costs that do not fit, products sold at a loss and gaps in the data.

Written rules over computed figures. No match means no item.
"""

import uuid
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import case, distinct, func, select
from sqlalchemy.orm import Session

from app.core.models import Organisation, Product, Upload
from app.core.numbers import ExactDecimal
from app.imports.service import now_readable
from app.metrics.figure import Unit
from app.metrics.period import Period
from app.metrics.sales import SalesFilter, _facts, _measures, costs

MAX_LOSS_ITEMS = 3


class AttentionItem(BaseModel):
    key: str
    title: str
    detail: str
    value: ExactDecimal | None = None
    unit: Unit | None = None
    action: Literal["open_product", "open_data", "open_upload", "upload_products"]
    product: str | None = None
    upload: uuid.UUID | None = None


def _count(number: int, one: str, many: str) -> str:
    return f"{number:,} {one if number == 1 else many}"


def attention(db: Session, organisation: Organisation, period: Period) -> list[AttentionItem]:
    facts = _facts(organisation, period, SalesFilter()).subquery()
    measures = _measures(facts)
    items: list[AttentionItem] = []

    found = costs(db, organisation, period)
    if found.do_not_fit:
        items.append(
            AttentionItem(
                key="costs_do_not_fit",
                title="The costs do not fit these sales",
                detail=(
                    f"{found.above:,} of {_count(found.known, 'order line', 'order lines')} cost "
                    "more than they were sold for, so the profit says little. Read the file again "
                    "and say what its cost column means, or leave it out."
                ),
                action="open_data",
            )
        )
    profit = measures["gross_profit"]
    losses = db.execute(
        select(
            facts.c.product,
            func.max(facts.c.product_name).label("name"),
            profit.label("profit"),
            measures["orders"].label("orders"),
        )
        .where(facts.c.product.is_not(None))
        .group_by(facts.c.product)
        .having(profit < 0, measures["covered_lines"] == measures["lines"])
        .order_by(profit)
        # Then every product seems to lose money, and that says nothing about any of them.
        .limit(0 if found.do_not_fit else MAX_LOSS_ITEMS)
    ).all()
    items += [
        AttentionItem(
            key=f"loss:{row.product}",
            title=f"{row.name or row.product} is sold at a loss",
            detail=f"Gross profit in this period, from {_count(row.orders, 'order', 'orders')}.",
            value=row.profit,
            unit="money",
            action="open_product",
            product=row.product,
        )
        for row in losses
    ]

    imports = db.scalars(
        select(Upload).where(Upload.organisation_id == organisation.id, Upload.dataset == "sales")
    )
    for upload in imports:
        if columns := now_readable(db, upload):
            items.append(
                AttentionItem(
                    key=f"new_columns:{upload.id}",
                    title=(
                        f"{upload.filename} has {_count(len(columns), 'column', 'columns')} that "
                        "the app can use now"
                    ),
                    detail=f"{', '.join(columns.values())}. Open the import and read it again.",
                    action="open_upload",
                    upload=upload.id,
                )
            )

    lines, whole, covered, orders, unnamed, unknown = db.execute(
        select(
            measures["lines"],
            measures["whole_orders"],
            measures["covered_lines"],
            measures["orders"],
            func.count(distinct(case((facts.c.customer_ref.is_(None), facts.c.order_ref)))),
            func.count(distinct(case((facts.c.product_name.is_(None), facts.c.product)))),
        )
    ).one()
    if whole:
        items.append(
            AttentionItem(
                key="whole_orders",
                title=f"{_count(whole, 'order was', 'orders were')} uploaded without products",
                detail="Quantity, profit and everything about products leave them out.",
                action="open_data",
            )
        )
    if no_cost := lines - whole - covered:
        items.append(
            AttentionItem(
                key="missing_cost",
                title=f"{_count(no_cost, 'line has', 'lines have')} no unit cost",
                detail="Profit and margin leave these sales out.",
                action="upload_products",
            )
        )
    has_products = db.scalar(
        select(func.count())
        .select_from(Product)
        .where(Product.organisation_id == organisation.id, Product.is_current)
    )
    if unknown and has_products:
        items.append(
            AttentionItem(
                key="unknown_products",
                title=f"{_count(unknown, 'product', 'products')} missing from your Products upload",
                detail="Their sales have no name or category.",
                action="upload_products",
            )
        )
    if unnamed:
        items.append(
            AttentionItem(
                key="missing_customer",
                title=f"{unnamed:,} of {_count(orders, 'order', 'orders')} without a customer ID",
                detail="They cannot be linked to a customer.",
                action="open_data",
            )
        )
    skipped = db.scalar(
        select(func.coalesce(func.sum(Upload.rejected_count), 0)).where(
            Upload.organisation_id == organisation.id, Upload.status == "committed"
        )
    )
    if skipped:
        items.append(
            AttentionItem(
                key="skipped_rows",
                title=f"{_count(int(skipped), 'row was', 'rows were')} skipped during import",
                detail="Figures do not include them. Fix the rows and upload them again.",
                action="open_data",
            )
        )
    sources = select(facts.c.upload_id).union(select(facts.c.cost_upload_id))
    taxes = set(db.scalars(select(distinct(Upload.tax)).where(Upload.id.in_(sources))))
    if {"included", "excluded"} <= taxes:
        items.append(
            AttentionItem(
                key="mixed_tax",
                title="Some files include tax and others do not",
                detail="Figures add the two together. Import all amounts with tax, or all without.",
                action="open_data",
            )
        )
    foreign = _facts(organisation, period, SalesFilter(), other_currencies=True).subquery()
    foreign_lines = db.scalar(select(func.count()).select_from(foreign))
    if foreign_lines:
        items.append(
            AttentionItem(
                key="other_currency",
                title=(
                    f"{_count(foreign_lines, 'order line is', 'order lines are')} "
                    f"not in {organisation.currency}"
                ),
                detail="Currencies are never added together, so figures leave these out.",
                value=Decimal(foreign_lines),
                unit="count",
                action="open_data",
            )
        )
    return items
