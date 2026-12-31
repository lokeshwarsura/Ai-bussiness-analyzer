"""Date ranges. Presets end on the company's latest order, not on today, because
data arrives by upload and may be weeks old."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

Preset = Literal[
    "last_30_days", "last_90_days", "last_12_months", "financial_year", "all", "custom"
]


@dataclass(frozen=True)
class Period:
    start: date
    end: date

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise ValueError("The end date is before the start date.")

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def previous(self) -> "Period":
        """The equal number of days just before this period."""
        return Period(self.start - timedelta(days=self.days), self.start - timedelta(days=1))

    def last_year(self) -> "Period":
        return Period(year_before(self.start), year_before(self.end))


def year_before(day: date) -> date:
    """29 February has no match in the year before, so it becomes the 28th."""
    try:
        return day.replace(year=day.year - 1)
    except ValueError:
        return day.replace(year=day.year - 1, day=28)


def resolve(
    preset: Preset,
    data: Period,
    financial_year_start_month: int,
    start: date | None = None,
    end: date | None = None,
) -> Period:
    match preset:
        case "last_30_days":
            return Period(data.end - timedelta(days=29), data.end)
        case "last_90_days":
            return Period(data.end - timedelta(days=89), data.end)
        case "last_12_months":
            return Period(year_before(data.end) + timedelta(days=1), data.end)
        case "financial_year":
            year = data.end.year - (data.end.month < financial_year_start_month)
            return Period(date(year, financial_year_start_month, 1), data.end)
        case "custom":
            if start is None or end is None:
                raise ValueError("Choose both a start and an end date.")
            return Period(start, end)
    return data
