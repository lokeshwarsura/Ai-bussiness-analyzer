"""The one place where marketing figures are defined.

Clicks and attributed revenue are optional in an upload. An empty cell is not a
zero, so a figure uses only the rows that have the cell, and says how much of
the spend those rows are.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import ColumnElement, Row, and_, exists, func, select
from sqlalchemy.orm import Session

from app.core.models import MarketingSpend, Organisation
from app.core.numbers import ratio
from app.metrics import sales
from app.metrics.figure import Exclusion, Figure, PeriodOut, Provenance, Unit, compare
from app.metrics.period import Period
from app.metrics.sales import SKIPPED, SalesFilter, paged, source_uploads

DEFINITIONS = {
    "spend": "Sum of the spend in your marketing files.",
    "clicks": "Sum of the clicks in your marketing files, for rows that have them.",
    "attributed_revenue": (
        "Sum of the revenue that your marketing files credit to a channel, for rows that have it. "
        "It is not checked against your orders, and two channels can both count the same order."
    ),
    "return_on_ad_spend": (
        "Attributed revenue divided by spend, for rows that have attributed revenue. 3× means "
        "that each 1 spent brought in 3. Below 1× it brought in less than was spent. What the "
        "goods cost you is not taken off."
    ),
}
CHANNELS = (
    "Every row of your marketing files, added up by channel. Return is attributed revenue divided "
    "by spend, for rows that have attributed revenue."
)
NOTHING_UPLOADED = "Upload your marketing spend to see this."
NOTHING_IN_PERIOD = "There is no marketing in your files for this period."


@dataclass(frozen=True)
class Recorded:
    """The rows in which an optional cell is filled in."""

    total: Decimal | None
    rows: int
    spend: Decimal


@dataclass(frozen=True)
class Spent:
    rows: int
    spend: Decimal
    clicks: Recorded
    revenue: Recorded

    def complete(self, cell: Recorded) -> bool:
        return cell.rows == self.rows

    def coverage(self, cell: Recorded) -> Decimal | None:
        """Share of the spend that has the cell, when that is only a part."""
        if not cell.rows or cell.spend == self.spend:
            return None
        return ratio(cell.spend, self.spend)

    @property
    def return_on_spend(self) -> Decimal | None:
        if self.revenue.total is None or self.revenue.spend <= 0:
            return None
        return ratio(self.revenue.total, self.revenue.spend)


@dataclass(frozen=True)
class Channel:
    channel: str
    spend: Decimal
    share: Decimal | None
    clicks: Decimal | None
    clicks_complete: bool
    attributed_revenue: Decimal | None
    revenue_complete: bool
    return_on_ad_spend: Decimal | None
    coverage: Decimal | None
    days: int
    """From its first to its last day in the period."""


@dataclass(frozen=True)
class Channels:
    reason: str | None
    needs_upload: str | None
    provenance: Provenance
    total: int
    channels: list[Channel]


def _rows(organisation: Organisation) -> tuple[ColumnElement[bool], ...]:
    return MarketingSpend.organisation_id == organisation.id, MarketingSpend.is_current


def _in(
    organisation: Organisation, period: Period, channel: str | None = None
) -> ColumnElement[bool]:
    return and_(
        *_rows(organisation),
        *([MarketingSpend.channel == channel] if channel is not None else []),
        MarketingSpend.currency == organisation.currency,
        MarketingSpend.spend_date.between(period.start, period.end),
    )


def data_range(db: Session, organisation: Organisation) -> Period | None:
    """First and last day with marketing in the company's currency."""
    first, last = db.execute(
        select(func.min(MarketingSpend.spend_date), func.max(MarketingSpend.spend_date)).where(
            *_rows(organisation), MarketingSpend.currency == organisation.currency
        )
    ).one()
    return Period(first, last) if first else None


def _measures() -> list[ColumnElement]:
    spend = func.coalesce(func.sum(MarketingSpend.spend), Decimal(0))
    columns = [func.count().label("rows"), spend.label("spend")]
    for name, cell in (
        ("clicks", MarketingSpend.clicks),
        ("revenue", MarketingSpend.attributed_revenue),
    ):
        recorded = func.sum(MarketingSpend.spend).filter(cell.is_not(None))
        columns += [
            func.sum(cell).label(f"{name}_total"),
            func.count(cell).label(f"{name}_rows"),
            func.coalesce(recorded, Decimal(0)).label(f"{name}_spend"),
        ]
    return columns


def _spent(row: Row[Any]) -> Spent:
    return Spent(
        rows=row.rows,
        spend=row.spend,
        clicks=Recorded(row.clicks_total, row.clicks_rows, row.clicks_spend),
        revenue=Recorded(row.revenue_total, row.revenue_rows, row.revenue_spend),
    )


def _totals(
    db: Session, organisation: Organisation, period: Period, channel: str | None = None
) -> Spent:
    wanted = _in(organisation, period, channel)
    return _spent(db.execute(select(*_measures()).where(wanted)).one())


# --- Where the figures come from ----------------------------------------------


@dataclass(frozen=True)
class _Origin:
    """What all marketing figures of one period have in common."""

    spent: Spent | None
    # Why there is nothing to show, and the upload that would help.
    reason: str | None
    needs_upload: str | None
    explain: Callable[[str, int, list[Exclusion]], Provenance]


def _origin(
    db: Session, organisation: Organisation, period: Period | None, channel: str | None = None
) -> _Origin:
    now = datetime.now(UTC)
    uploads, excluded = [], []

    def explain(definition: str, used: int, missing: list[Exclusion]) -> Provenance:
        return Provenance(
            definition=definition,
            period=PeriodOut(start=period.start, end=period.end) if period else None,
            records_used=used,
            record_name="marketing rows",
            excluded=[*excluded, *missing],
            uploads=uploads,
            calculated_at=now,
        )

    if period is None:
        if db.scalar(select(exists().where(*_rows(organisation)))):
            reason = f"None of your marketing spend is in {organisation.currency}."
            return _Origin(None, reason, None, explain)
        return _Origin(None, NOTHING_UPLOADED, "marketing", explain)

    ids: frozenset[uuid.UUID] = frozenset(
        db.scalars(
            select(MarketingSpend.upload_id).where(_in(organisation, period, channel)).distinct()
        )
    )
    uploads, skipped = source_uploads(db, ids)
    if skipped:
        excluded.append(Exclusion(reason=SKIPPED, count=skipped))
    foreign = db.scalar(
        select(func.count()).where(
            *_rows(organisation),
            MarketingSpend.currency != organisation.currency,
            MarketingSpend.spend_date.between(period.start, period.end),
            *([MarketingSpend.channel == channel] if channel is not None else []),
        )
    )
    if foreign:
        reason = f"Rows in a currency other than {organisation.currency}"
        excluded.append(Exclusion(reason=reason, count=foreign))
    spent = _totals(db, organisation, period, channel)
    return _Origin(spent, None if spent.rows else NOTHING_IN_PERIOD, None, explain)


# --- Figures ------------------------------------------------------------------


@dataclass(frozen=True)
class _Metric:
    key: str
    label: str
    unit: Unit
    value: Callable[[Spent], Decimal | None]
    # The optional cell that the figure needs, and what that is called.
    cell: Callable[[Spent], Recorded] | None = None
    cell_name: str = ""
    add: str = ""


def _revenue(spent: Spent) -> Recorded:
    return spent.revenue


_REVENUE = {"cell": _revenue, "cell_name": "attributed revenue", "add": "Add it"}

METRICS = (
    _Metric("spend", "Spend", "money", lambda spent: spent.spend),
    _Metric(
        "clicks",
        "Clicks",
        "count",
        lambda spent: spent.clicks.total,
        cell=lambda spent: spent.clicks,
        cell_name="clicks",
        add="Add them",
    ),
    _Metric(
        "attributed_revenue",
        "Attributed revenue",
        "money",
        lambda spent: spent.revenue.total,
        **_REVENUE,
    ),
    _Metric(
        "return_on_ad_spend",
        "Return on ad spend",
        "multiple",
        lambda spent: spent.return_on_spend,
        **_REVENUE,
    ),
)


def _read(metric: _Metric, spent: Spent) -> tuple[Decimal | str, str | None]:
    """The value, or the reason there is none and the upload that would help."""
    if not spent.rows:
        return NOTHING_IN_PERIOD, None
    if metric.cell and not metric.cell(spent).rows:
        reason = f"None of this spend has {metric.cell_name} recorded."
        return f"{reason} {metric.add} to your Marketing upload.", "marketing"
    value = metric.value(spent)
    if value is None:
        reason = "Nothing was spent where revenue is recorded, so there is no return to work out."
        return reason, None
    return value, None


def summary(
    db: Session,
    organisation: Organisation,
    period: Period | None,
    data: Period | None,
    channel: str | None = None,
) -> list[Figure]:
    """The figures of all channels together, or of one."""
    origin = _origin(db, organisation, period, channel)
    spent = origin.spent
    earlier = []
    if period and data and spent and spent.rows:
        for basis, other in (
            ("previous_period", period.previous()),
            ("last_year", period.last_year()),
        ):
            covered = other.start >= data.start
            earlier.append(
                (basis, other, _totals(db, organisation, other, channel) if covered else None)
            )

    figures = []
    for metric in METRICS:
        used, missing, coverage, comparisons = 0, [], None, []
        if spent is None:
            value, needs = origin.reason or "", origin.needs_upload
        else:
            value, needs = _read(metric, spent)
            used = spent.rows
            if metric.cell and spent.rows:
                cell = metric.cell(spent)
                used, coverage = cell.rows, spent.coverage(cell)
                if not spent.complete(cell):
                    reason = f"Rows with no {metric.cell_name}"
                    missing = [Exclusion(reason=reason, count=spent.rows - cell.rows)]
        for basis, other, before in earlier:
            partial = metric.cell and any(
                not found.complete(metric.cell(found)) for found in (spent, before) if found
            )
            comparisons.append(
                compare(
                    metric.unit,
                    value,
                    basis,
                    other,
                    _read(metric, before)[0] if before else None,
                    data,
                    f"Some spend has no {metric.cell_name} recorded, so the two periods are not "
                    "comparable."
                    if partial
                    else None,
                )
            )
        absent = isinstance(value, str)
        figures.append(
            Figure(
                key=metric.key,
                label=metric.label,
                unit=metric.unit,
                currency=organisation.currency if metric.unit == "money" else None,
                value=None if absent else value,
                reason=value if absent else None,
                needs_upload=needs,
                coverage=None if absent else coverage,
                coverage_of="spend",
                provenance=origin.explain(DEFINITIONS[metric.key], used, missing),
                comparisons=[item for item in comparisons if item],
            )
        )
    return figures


def sold_less(
    db: Session, organisation: Organisation, period: Period | None, figures: list[Figure]
) -> Decimal | None:
    """The revenue of all orders in the period, if the marketing files credit
    more than that to channels. Then they count some of it more than once.

    Says nothing when the orders do not reach over the whole period, or when
    some are not counted: those could be the ones that marketing brought in."""
    credited = next(item.value for item in figures if item.key == "attributed_revenue")
    data = sales.data_range(db, organisation)
    if period is None or credited is None or data is None:
        return None
    if data.start > period.start or data.end < period.end:
        return None
    _, left_out = sales.line_sources(db, organisation, period)
    if left_out:
        return None
    sold = sales.totals(db, organisation, period, SalesFilter()).revenue
    return sold if sold < credited else None


# --- Channels -----------------------------------------------------------------


def channels(
    db: Session, organisation: Organisation, period: Period | None, limit: int, offset: int
) -> Channels:
    """Spend and return by channel, the most expensive first."""
    origin = _origin(db, organisation, period)
    if period is None or origin.spent is None or origin.reason:
        nothing = origin.explain(CHANNELS, 0, [])
        return Channels(origin.reason, origin.needs_upload, nothing, 0, [])
    everything = origin.spent
    total, rows = paged(
        db,
        select(
            MarketingSpend.channel,
            func.min(MarketingSpend.spend_date).label("first_day"),
            func.max(MarketingSpend.spend_date).label("last_day"),
            *_measures(),
        )
        .where(_in(organisation, period))
        .group_by(MarketingSpend.channel),
        [func.sum(MarketingSpend.spend).desc(), MarketingSpend.channel],
        limit,
        offset,
    )
    found = []
    for row in rows:
        spent = _spent(row)
        found.append(
            Channel(
                channel=row.channel,
                spend=spent.spend,
                share=ratio(spent.spend, everything.spend) if everything.spend else None,
                clicks=spent.clicks.total,
                clicks_complete=spent.complete(spent.clicks),
                attributed_revenue=spent.revenue.total,
                revenue_complete=spent.complete(spent.revenue),
                return_on_ad_spend=spent.return_on_spend,
                coverage=spent.coverage(spent.revenue),
                days=(row.last_day - row.first_day).days + 1,
            )
        )
    return Channels(None, None, origin.explain(CHANNELS, everything.rows, []), total, found)
