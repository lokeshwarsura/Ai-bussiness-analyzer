"""Where the revenue came from: one list for each thing that the files record.

Every list adds up to the revenue of the sales it is about. What does not fit on
the screen is one line, and so are the orders that have no products.
"""

from collections import defaultdict
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from sqlalchemy import case, distinct, func, literal, or_, select, tuple_
from sqlalchemy.orm import Session

from app.core.models import Organisation
from app.core.numbers import ratio
from app.metrics.period import Period
from app.metrics.sales import NOT_RECORDED, Dimension, SalesFilter, _facts

LISTS: tuple[Dimension, ...] = (
    *("category", "region", "channel", "salesperson"),
    *("payment_method", "customer_type", "campaign"),
)


@dataclass(frozen=True)
class Part:
    key: str | None
    revenue: Decimal
    orders: int
    share: Decimal | None


@dataclass(frozen=True)
class Others:
    groups: int
    revenue: Decimal
    share: Decimal | None


@dataclass(frozen=True)
class Whole:
    """Orders that were uploaded without products, so they have no category."""

    orders: int
    revenue: Decimal
    share: Decimal | None


@dataclass(frozen=True)
class Split:
    dimension: Dimension
    groups: list[Part]
    others: Others | None
    without_products: Whole | None
    total: Decimal


def splits(
    db: Session, organisation: Organisation, period: Period, filters: SalesFilter, limit: int
) -> tuple[list[Split], list[Dimension]]:
    """The lists, and what nothing is recorded for. A filter does not shorten its own
    list, because a choice means little without the others beside it."""
    chosen = {name for name in LISTS if getattr(filters, name) is not None}
    found = _read(db, organisation, period, filters, [x for x in LISTS if x not in chosen], limit)
    for name in chosen:
        others = replace(filters, **{name: None})
        found |= _read(db, organisation, period, others, [name], limit, getattr(filters, name))
    shown = [found[name] for name in LISTS if name in found]
    return (
        [split for split in shown if _says_something(split)],
        [split.dimension for split in shown if not _says_something(split)],
    )


def _says_something(split: Split) -> bool:
    return split.others is not None or any(part.key is not None for part in split.groups)


def _read(
    db: Session,
    organisation: Organisation,
    period: Period,
    filters: SalesFilter,
    names: list[Dimension],
    limit: int,
    wanted: str | None = None,
) -> dict[Dimension, Split]:
    """All lists in one pass over the sales."""
    if not names:
        return {}
    facts = _facts(organisation, period, filters).subquery()
    whole = facts.c.quantity.is_(None)
    columns = {name: facts.c[name] for name in names}
    # Each row of the result belongs to the one list that it is grouped by.
    in_list = {name: func.grouping(column) == 0 for name, column in columns.items()}
    grouped = (
        select(
            case(*((test, literal(name)) for name, test in in_list.items())).label("name"),
            func.coalesce(*columns.values(), literal(None)).label("key"),
            # Only a category can be missing because an order has no products.
            (
                case((func.grouping(whole) == 0, whole), else_=False)
                if "category" in columns
                else literal(False)
            ).label("whole"),
            func.sum(facts.c.amount).label("revenue"),
            func.count(distinct(facts.c.order_ref)).label("orders"),
        )
        .group_by(
            func.grouping_sets(
                *(
                    tuple_(column, whole) if name == "category" else tuple_(column)
                    for name, column in columns.items()
                )
            )
        )
        .subquery()
    )
    own = {"partition_by": [grouped.c.name, grouped.c.whole]}
    place = func.row_number().over(
        **own, order_by=[grouped.c.revenue.desc(), grouped.c.key.asc().nulls_last()]
    )
    ranked = select(
        grouped,
        place.label("place"),
        func.sum(grouped.c.revenue).over(**own).label("total"),
        func.count().over(**own).label("found"),
    ).subquery()
    shown = [ranked.c.place <= limit]
    if wanted is not None:
        shown.append(ranked.c.key.is_(None) if wanted == NOT_RECORDED else ranked.c.key == wanted)
    rows: dict[Dimension, list[Any]] = defaultdict(list)
    for row in db.execute(select(ranked).where(or_(*shown)).order_by(ranked.c.place)):
        rows[row.name].append(row)
    return {name: _split(name, rows[name]) for name in names if rows[name]}


def _split(name: Dimension, rows: list[Any]) -> Split:
    listed = [row for row in rows if not row.whole]
    apart = [row for row in rows if row.whole]
    total = sum((part[0].total for part in (listed, apart) if part), Decimal(0))

    def share(revenue: Decimal) -> Decimal | None:
        return ratio(revenue, total) if total > 0 else None

    parts = [Part(row.key, row.revenue, row.orders, share(row.revenue)) for row in listed]
    others = None
    if listed and listed[0].found > len(listed):
        rest = listed[0].total - sum((row.revenue for row in listed), Decimal(0))
        others = Others(listed[0].found - len(listed), rest, share(rest))
    return Split(
        dimension=name,
        groups=parts,
        others=others,
        without_products=(
            Whole(apart[0].orders, apart[0].revenue, share(apart[0].revenue)) if apart else None
        ),
        total=total,
    )
