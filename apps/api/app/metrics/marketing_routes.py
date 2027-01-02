"""Marketing over HTTP. No calculation happens in this file."""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from app.core.numbers import ExactDecimal
from app.metrics import marketing
from app.metrics.figure import Analysis, Figure, PeriodOut
from app.metrics.period import Preset
from app.metrics.remembered import remembered
from app.metrics.routes import Dates, choose, period_out
from app.organisations.context import Viewer

router = APIRouter(prefix="/organisations/{organisation_id}/metrics/marketing", tags=["marketing"])


def dates(
    context: Viewer,
    preset: Preset = "last_12_months",
    start: date | None = None,
    end: date | None = None,
) -> Dates:
    """Presets end on the last day of marketing, which can be another day than
    the last order."""
    data = marketing.data_range(context.db, context.organisation)
    return choose(context, data, preset, start, end)


InDates = Annotated[Dates, Depends(dates)]


class MarketingSummary(BaseModel):
    currency: str
    data: PeriodOut | None
    period: PeriodOut | None
    figures: list[Figure]
    sold: ExactDecimal | None
    """The revenue of all orders in the period, only if less than was attributed."""


class ChannelOut(BaseModel):
    channel: str
    spend: ExactDecimal
    share: ExactDecimal | None
    clicks: ExactDecimal | None
    clicks_complete: bool
    attributed_revenue: ExactDecimal | None
    revenue_complete: bool
    return_on_ad_spend: ExactDecimal | None
    """Only from rows that have attributed revenue."""
    coverage: ExactDecimal | None
    """Share of the spend with attributed revenue, when that is only a part."""


class ChannelList(Analysis):
    currency: str
    total: int
    channels: list[ChannelOut]


@remembered(router, "/summary")
def read_marketing(chosen: InDates) -> MarketingSummary:
    db, organisation = chosen.context.db, chosen.context.organisation
    figures = marketing.summary(db, organisation, chosen.period, chosen.data)
    return MarketingSummary(
        currency=organisation.currency,
        data=period_out(chosen.data),
        period=period_out(chosen.period),
        figures=figures,
        sold=marketing.sold_less(db, organisation, chosen.period, figures),
    )


@remembered(router, "/channels")
def read_channels(
    chosen: InDates,
    limit: Annotated[int, Query(ge=1, le=200)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> ChannelList:
    db, organisation = chosen.context.db, chosen.context.organisation
    found = marketing.channels(db, organisation, chosen.period, limit, offset)
    return ChannelList(
        currency=organisation.currency,
        reason=found.reason,
        needs_upload=found.needs_upload,
        provenance=found.provenance,
        total=found.total,
        channels=[ChannelOut.model_validate(item, from_attributes=True) for item in found.channels],
    )
