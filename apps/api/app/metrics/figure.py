"""The shape of every number the product shows.

A figure is either available, with its value and where it came from, or not
available, with the reason and what to upload. There is no third state.
"""

import uuid
from datetime import date, datetime
from typing import Literal, Self

from pydantic import BaseModel, model_validator

from app.core.numbers import ExactDecimal

Unit = Literal["money", "count", "ratio"]


class PeriodOut(BaseModel):
    start: date
    end: date


class SourceUpload(BaseModel):
    id: uuid.UUID
    filename: str
    version: int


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


class Comparison(BaseModel):
    basis: Literal["previous_period", "last_year"]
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
    # Share of revenue the figure covers, when it cannot cover all of it.
    coverage: ExactDecimal | None = None
    provenance: Provenance
    comparisons: list[Comparison] = []

    @model_validator(mode="after")
    def value_or_reason(self) -> Self:
        if (self.value is None) == (self.reason is None):
            raise ValueError("A figure has either a value or a reason for its absence.")
        return self
