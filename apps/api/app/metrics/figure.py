"""The shape of every number the product shows.

A figure is either available, with its value and where it came from, or not
available, with the reason and what to upload. There is no third state.
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from app.core.models import Upload
from app.core.numbers import ExactDecimal, ratio
from app.imports.datasets import DATASETS
from app.metrics.period import Period

Unit = Literal["money", "count", "ratio", "multiple"]


class PeriodOut(BaseModel):
    start: date
    end: date


class SourceUpload(BaseModel):
    id: uuid.UUID
    filename: str
    version: int
    # What the person who imported it said about tax in its amounts.
    tax: Literal["included", "excluded", "unknown"] | None = None
    # Values that the person typed for every row, by the name of the field.
    typed: dict[str, str] = {}

    @classmethod
    def of(cls, upload: Upload) -> Self:
        labels = {item.key: item.label for item in DATASETS[upload.dataset].fields}
        return cls(
            id=upload.id,
            filename=upload.filename,
            version=upload.version,
            tax=upload.tax,
            typed={labels[key]: value for key, value in upload.fixed_values.items()},
        )


class Exclusion(BaseModel):
    reason: str
    count: int


class Provenance(BaseModel):
    definition: str
    period: PeriodOut | None
    records_used: int
    record_name: str
    excluded: list[Exclusion]
    uploads: list[SourceUpload]
    calculated_at: datetime


Basis = Literal["previous_period", "last_year"]


class Comparison(BaseModel):
    basis: Basis
    period: PeriodOut
    value: ExactDecimal | None = None
    change: ExactDecimal | None = None
    change_unit: Literal["ratio", "points"] = "ratio"
    reason: str | None = None

    @model_validator(mode="after")
    def value_or_reason(self) -> Self:
        if (self.change is None) == (self.reason is None):
            raise ValueError("A comparison has either a change or a reason for its absence.")
        return self


class Figure(BaseModel):
    key: str
    label: str
    unit: Unit
    currency: str | None
    value: ExactDecimal | None
    reason: str | None = None
    needs_upload: str | None = None
    # Share of revenue or spend the figure covers, when it cannot cover all of it.
    coverage: ExactDecimal | None = None
    coverage_of: Literal["revenue", "spend"] = "revenue"
    provenance: Provenance
    comparisons: list[Comparison] = []

    @model_validator(mode="after")
    def value_or_reason(self) -> Self:
        if (self.value is None) == (self.reason is None):
            raise ValueError("A figure has either a value or a reason for its absence.")
        return self


class Analysis(BaseModel):
    """A table or list with its origin. Without a result it gives the reason."""

    # A value with a default is always sent, and the API description says so.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)

    reason: str | None = None
    needs_upload: str | None = None
    provenance: Provenance


def compare(
    unit: Unit,
    now: Decimal | str,
    basis: Basis,
    period: Period,
    before: Decimal | str | None,
    data: Period,
    not_comparable: str | None = None,
) -> Comparison | None:
    """How a value changed. Text in place of a value is the reason it is missing.

    `before` is None when the data does not reach back over the earlier period.
    The answer is None when there is no value now, so nothing to compare."""
    if isinstance(now, str):
        return None
    out = {"basis": basis, "period": PeriodOut(start=period.start, end=period.end)}
    if before is None:
        starts = f"{data.start.day} {data.start:%b %Y}"
        return Comparison(**out, reason=f"Your data starts on {starts}, after that period begins.")
    if isinstance(before, str):
        return Comparison(**out, reason="There is nothing to compare with in that period.")
    if not_comparable:
        return Comparison(**out, reason=not_comparable)
    if unit == "ratio":
        return Comparison(**out, value=before, change=now - before, change_unit="points")
    if before <= 0:
        reason = "The earlier value is not above zero, so there is no growth rate."
        return Comparison(**out, value=before, reason=reason)
    return Comparison(**out, value=before, change=ratio(now - before, before))
