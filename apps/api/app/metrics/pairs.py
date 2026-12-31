"""Products bought together in the same order.

If two products had nothing to do with each other, some orders would still
contain both by chance: (orders with A) x (orders with B) / (all orders). A pair
is shown only when it is in more orders than that.
"""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import Numeric, and_, cast, func, select
from sqlalchemy.orm import Session

from app.analytics.minimums import MINIMUMS
from app.core.models import Organisation
from app.core.numbers import ratio
from app.metrics.period import Period
from app.metrics.sales import SalesFilter, _facts, paged

DEFINITION = (
    "Orders that contain both products, compared with how many would by chance: orders with one "
    "times orders with the other, divided by all orders. Returned lines do not count. Shown are "
    f"pairs in at least {MINIMUMS.pairs_min_orders} orders that go together more than by chance, "
    "furthest above chance first."
)

# An order with more products than this is not a basket. It is usually an order
# ID that was used again and again, and it would make millions of pairs.
MAX_PRODUCTS = 100


@dataclass(frozen=True)
class Pair:
    first: str
    first_name: str | None
    second: str
    second_name: str | None
    together: int
    by_chance: Decimal
    # Of the orders with one product, the share that also has the other.
    share_of_first: Decimal
    share_of_second: Decimal


@dataclass(frozen=True)
class Pairs:
    orders: int
    several_products: int
    too_large: int
    total: int
    pairs: list[Pair]


def pairs(
    db: Session, organisation: Organisation, period: Period, limit: int, offset: int = 0
) -> Pairs:
    facts = _facts(organisation, period, SalesFilter()).subquery()
    items = (
        select(
            facts.c.order_ref, facts.c.product, func.max(facts.c.product_name).label("product_name")
        )
        .where(facts.c.quantity > 0, facts.c.product.is_not(None))
        .group_by(facts.c.order_ref, facts.c.product)
        .cte("items")
    )
    sizes = (
        select(items.c.order_ref, func.count().label("size"))
        .group_by(items.c.order_ref)
        .cte("sizes")
    )
    fits = sizes.c.size <= MAX_PRODUCTS
    orders, several, too_large = db.execute(
        select(
            func.count().filter(fits),
            func.count().filter(fits, sizes.c.size >= 2),
            func.count().filter(~fits),
        )
    ).one()
    if several < MINIMUMS.pairs_multi_item_orders:
        return Pairs(orders, several, too_large, 0, [])

    kept = (
        select(items, sizes.c.size)
        .join(sizes, sizes.c.order_ref == items.c.order_ref)
        .where(fits)
        .cte("kept")
    )
    alone = (
        select(
            kept.c.product,
            func.max(kept.c.product_name).label("product_name"),
            func.count().label("orders"),
        )
        .group_by(kept.c.product)
        .cte("alone")
    )
    left, right = kept.alias("left_item"), kept.alias("right_item")
    both = (
        select(
            left.c.product.label("first"),
            right.c.product.label("second"),
            func.count().label("together"),
        )
        .join(
            right,
            and_(right.c.order_ref == left.c.order_ref, right.c.product > left.c.product),
        )
        .where(left.c.size >= 2)
        .group_by(left.c.product, right.c.product)
        .having(func.count() >= MINIMUMS.pairs_min_orders)
        .subquery()
    )
    one, other = alone.alias("one"), alone.alias("other")
    by_chance = cast(one.c.orders, Numeric) * other.c.orders / orders
    found, rows = paged(
        db,
        select(
            both,
            one.c.product_name.label("first_name"),
            one.c.orders.label("first_orders"),
            other.c.product_name.label("second_name"),
            other.c.orders.label("second_orders"),
        )
        .join(one, one.c.product == both.c.first)
        .join(other, other.c.product == both.c.second)
        .where(both.c.together > by_chance),
        [(both.c.together - by_chance).desc(), both.c.first, both.c.second],
        limit,
        offset,
    )
    return Pairs(
        orders,
        several,
        too_large,
        found,
        [
            Pair(
                first=row.first,
                first_name=row.first_name,
                second=row.second,
                second_name=row.second_name,
                together=row.together,
                by_chance=(Decimal(row.first_orders) * row.second_orders / orders).quantize(
                    Decimal("0.1")
                ),
                share_of_first=ratio(row.together, row.first_orders),
                share_of_second=ratio(row.together, row.second_orders),
            )
            for row in rows
        ],
    )
