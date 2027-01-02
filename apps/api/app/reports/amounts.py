"""Numbers and dates written as the screens write them.

`apps/web/src/lib/format.ts` is the other side. Both are tested against the
same list, `amounts.json` next to that file.
"""

import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Literal

from babel.numbers import (
    format_currency,
    format_decimal,
    format_percent,
    get_currency_precision,
)

Kind = Literal["money", "estimate", "count", "ratio", "whole_ratio", "multiple"]
ESTIMATE_DIGITS = 3
"""An estimate is written without digits that nobody can know."""


def _locale(currency: str) -> str:
    """Rupees are grouped as 1,23,456."""
    return "en_IN" if currency == "INR" else "en"


def estimate(value: Decimal) -> Decimal:
    """The value with as many digits as an estimate deserves."""
    if not value:
        return Decimal(0)
    last = value.adjusted() - ESTIMATE_DIGITS + 1
    return value.quantize(Decimal(1).scaleb(last), rounding=ROUND_HALF_UP)


def _money(value: Decimal, currency: str, **options: object) -> str:
    text = format_currency(value, currency, locale=_locale(currency), **options)
    # Browsers keep a code such as AED apart from the digits.
    return re.sub(r"([^\W\d_])(?=\d)", "\\1\u00a0", text)


def _is_nothing(text: str) -> bool:
    return not re.search("[1-9]", text)


def written(value: Decimal | int, kind: Kind, currency: str) -> str:
    text = _written(value, kind, currency)
    # What is written as nothing has no minus: 0.0, not -0.0.
    return text.replace("-", "", 1) if _is_nothing(text) else text


def _written(value: Decimal | int, kind: Kind, currency: str) -> str:
    value, locale = Decimal(value), _locale(currency)
    with localcontext() as context:
        context.prec, context.rounding = 60, ROUND_HALF_UP
        match kind:
            case "money":
                return _money(value, currency)
            case "estimate":
                groups = "#,##,##0" if locale == "en_IN" else "#,##0"
                return _money(
                    estimate(value), currency, format=f"¤{groups}.######", currency_digits=False
                )
            case "ratio":
                return format_percent(value, "#,##0.0%", locale)
            case "whole_ratio":
                return format_percent(value, "#,##0%", locale)
            case "multiple":
                return f"{format_decimal(value, '#,##0.00', locale)}×"
        return format_decimal(value, locale=locale)


def change(value: Decimal, unit: Literal["ratio", "points"], currency: str) -> str:
    text = written(value, "ratio", currency)
    sign = "+" if value > 0 and not _is_nothing(text) else ""
    return sign + (text if unit == "ratio" else text.replace("%", " points"))


def decimals(currency: str) -> int:
    return get_currency_precision(currency)


def day(value: date) -> str:
    return f"{value.day} {value:%b %Y}"


def between(start: date, end: date) -> str:
    return day(start) if start == end else f"{day(start)} to {day(end)}"


def plural(number: int, one: str, many: str, currency: str) -> str:
    return f"{written(number, 'count', currency)} {one if number == 1 else many}"
