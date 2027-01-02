"""Exact decimals from database to browser. JSON numbers are floats, so figures
travel as strings."""

from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated

from pydantic import PlainSerializer, WithJsonSchema


def plain(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _divide(top: Decimal | int, bottom: Decimal | int, places: str) -> Decimal:
    return (Decimal(top) / bottom).quantize(Decimal(places), rounding=ROUND_HALF_UP)


def money_per(top: Decimal, bottom: Decimal | int) -> Decimal:
    return _divide(top, bottom, "0.0001")


def ratio(top: Decimal | int, bottom: Decimal | int) -> Decimal:
    return _divide(top, bottom, "0.000001")


ExactDecimal = Annotated[
    Decimal,
    PlainSerializer(plain, return_type=str, when_used="json"),
    WithJsonSchema({"type": "string", "format": "decimal"}),
]
