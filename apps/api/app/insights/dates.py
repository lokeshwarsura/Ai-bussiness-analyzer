"""One period for everything that is shown together.

The Sales and Marketing screens each end on the last day of their own data.
Suggestions, reports and the assistant put both side by side, so there the
dates of the sales count for both.
"""

from dataclasses import dataclass
from datetime import date
from typing import Annotated

from fastapi import Depends

from app.metrics import marketing, sales
from app.metrics.period import Period, Preset
from app.metrics.routes import Dates, choose
from app.organisations.context import OrgContext, Viewer


@dataclass(frozen=True)
class SharedDates:
    context: OrgContext
    data: Period | None
    period: Period | None
    sales: Dates
    marketing: Dates


def shared_dates(
    context: Viewer,
    preset: Preset = "last_12_months",
    start: date | None = None,
    end: date | None = None,
) -> SharedDates:
    sold = sales.data_range(context.db, context.organisation)
    spent = marketing.data_range(context.db, context.organisation)
    chosen = choose(context, sold or spent, preset, start, end)

    def of(data: Period | None) -> Dates:
        return Dates(context, data, chosen.period if data else None)

    return SharedDates(context, chosen.data, chosen.period, of(sold), of(spent))


InSharedDates = Annotated[SharedDates, Depends(shared_dates)]
