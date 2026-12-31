"""Turns cells into exact values, or explains why it cannot.

Nothing here guesses. `03/04/2026` and `1,234` each have two readings, so the
functions at the bottom look for proof in the rest of the file and return a
question for the user when there is none.
"""

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any
from zoneinfo import ZoneInfo

Cell = str | int | float | datetime | date | time | timedelta | bool | None

MAX_REF = 200
MAX_TEXT = 200
MAX_BODY = 10_000
MAX_DECIMALS = 20
MAX_MAGNITUDE = Decimal(10) ** 15

# Words that mean "empty" in a number or date column. Not applied to text
# columns, where "NA" can be North America.
_EMPTY_WORDS = {"n/a", "na", "null", "none", "nan", "-", "--", "#n/a"}

_SYMBOLS: dict[str, set[str]] = {
    "₹": {"INR"},
    "rs.": {"INR", "PKR", "LKR", "NPR"},
    "rs": {"INR", "PKR", "LKR", "NPR"},
    "$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN"},
    "€": {"EUR"},
    "£": {"GBP"},
    "¥": {"JPY", "CNY"},
}

_CODES = """
    AED AFN ALL AMD ANG AOA ARS AUD AWG AZN BAM BBD BDT BGN BHD BIF BMD BND BOB BRL BSD BTN
    BWP BYN BZD CAD CDF CHF CLP CNY COP CRC CUC CUP CVE CZK DJF DKK DOP DZD EGP ERN ETB EUR
    FJD FKP GBP GEL GHS GIP GMD GNF GTQ GYD HKD HNL HRK HTG HUF IDR ILS INR IQD IRR ISK JMD
    JOD JPY KES KGS KHR KMF KPW KRW KWD KYD KZT LAK LBP LKR LRD LSL LYD MAD MDL MGA MKD MMK
    MNT MOP MRU MUR MVR MWK MXN MYR MZN NAD NGN NIO NOK NPR NZD OMR PAB PEN PGK PHP PKR PLN
    PYG QAR RON RSD RUB RWF SAR SBD SCR SDG SEK SGD SHP SLE SLL SOS SRD SSP STN SVC SYP SZL
    THB TJS TMT TND TOP TRY TTD TWD TZS UAH UGX USD UYU UZS VES VND VUV WST XAF XCD XCG XDR
    XOF XPF XSU YER ZAR ZMW ZWG ZWL
"""
_CURRENCIES = frozenset(_CODES.split())


class CellError(ValueError):
    """The message is shown to the user, so it says what to fix."""


def is_blank(value: Cell) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _is_empty_word(value: Cell) -> bool:
    return isinstance(value, str) and value.strip().lower() in _EMPTY_WORDS


def as_text(value: Cell, limit: int = MAX_TEXT) -> str | None:
    if is_blank(value):
        return None
    if isinstance(value, bool):
        text = "TRUE" if value else "FALSE"
    elif isinstance(value, float):
        # Excel stores the ID 1001 as 1001.0. The two must be the same ID.
        text = str(int(value)) if value.is_integer() else format(value, ".15g")
    elif isinstance(value, datetime):
        text = value.date().isoformat()
    elif isinstance(value, date):
        text = value.isoformat()
    else:
        text = " ".join(str(value).split())
    if len(text) > limit:
        raise CellError(f"This is longer than {limit:,} characters")
    return text


def as_ref(value: Cell) -> str | None:
    text = as_text(value, MAX_REF)
    if text and re.fullmatch(r"\d(\.\d+)?[eE]\+\d+", text):
        raise CellError("A spreadsheet shortened this ID. Export the column as text")
    return text


def currency_code(text: str) -> str | None:
    """A code such as INR, or a sign that only one currency uses."""
    only = _SYMBOLS.get(text.strip().lower(), set())
    code = next(iter(only)) if len(only) == 1 else text.strip().upper()
    return code if code in _CURRENCIES else None


def as_currency(value: Cell) -> str | None:
    if is_blank(value):
        return None
    code = currency_code(str(value))
    if code is None:
        raise CellError("This is not a currency code, such as INR or USD")
    return code


# --- Numbers ------------------------------------------------------------------

# How a message names the currency an amount should be in.
UPLOAD_IS = "the upload is set to"
ROW_IS = "the row is in"


@dataclass(frozen=True)
class Share:
    """A discount written as a part of the price: 0.2 for 20%."""

    part: Decimal


_GROUPED = re.compile(r"-?(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})?(?:\.\d+)?")


def _strip_currency(text: str, currency: str | None, whose: str) -> str:
    """Without a currency to compare with, any known one is taken off."""
    lowered = text.lower()
    for symbol, currencies in _SYMBOLS.items():
        if lowered.startswith(symbol):
            found, rest = symbol, text[len(symbol) :]
        elif lowered.endswith(symbol):
            found, rest = symbol, text[: -len(symbol)]
        else:
            continue
        if currency and currency not in currencies:
            raise CellError(f"This is in {found}, but {whose} {currency}")
        return rest
    code = re.match(r"[A-Za-z]{3}(?=[\d.,(-])", text) or re.search(r"(?<=[\d)])[A-Za-z]{3}$", text)
    if code:
        name = code.group(0).upper()
        if currency is None and name not in _CURRENCIES:
            return text
        if currency and name != currency:
            raise CellError(f"This is in {name}, but {whose} {currency}")
        return text[: code.start()] + text[code.end() :]
    return text


def _clean_number(text: str, currency: str | None, whose: str = UPLOAD_IS) -> tuple[str, bool]:
    text = re.sub(r"[\s\u00a0\u202f\u2009'’]", "", text)
    text = text.replace("\u2212", "-").replace("\u2013", "-")
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    if text.startswith("-"):
        negative, text = not negative, text[1:]
    text = _strip_currency(text, currency, whose)
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    if text.startswith("-"):
        negative, text = not negative, text[1:]
    return text, negative


def _read_with_mark(text: str, mark: str) -> Decimal | None:
    if mark == ",":
        text = text.translate(str.maketrans(",.", ".,"))
    if not text or not _GROUPED.fullmatch(text) or not re.search(r"\d", text):
        return None
    try:
        return Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None


def parse_number(
    value: Cell, decimal_mark: str, currency: str | None, whose: str = UPLOAD_IS
) -> Decimal | None:
    if is_blank(value) or _is_empty_word(value):
        return None
    if isinstance(value, bool | date):
        raise CellError("This is not a number")
    if isinstance(value, int):
        number = Decimal(value)
    elif isinstance(value, float):
        if not math.isfinite(value):
            raise CellError("This is not a number")
        # Excel keeps 15 significant digits. This removes binary noise such as
        # 0.30000000000000004 and keeps every digit Excel itself shows.
        number = Decimal(format(value, ".15g"))
    else:
        text, negative = _clean_number(str(value), currency, whose)
        if "%" in text:
            raise CellError("This is a percentage. An amount is needed")
        if re.fullmatch(r"[\d.,]+[eE][+-]?\d+", text):
            raise CellError("A spreadsheet shortened this number. Export it with all its digits")
        parsed = _read_with_mark(text, decimal_mark)
        if parsed is None:
            raise CellError("This is not a number")
        number = -parsed if negative else parsed
    if abs(number) >= MAX_MAGNITUDE:
        raise CellError("This number is too large")
    if -number.as_tuple().exponent > MAX_DECIMALS:
        raise CellError(f"This has more than {MAX_DECIMALS} decimal places")
    return number


def parse_discount(value: Cell, decimal_mark: str, currency: str, whose: str) -> Any:
    """An amount, or a share when the cell says so with a % sign."""
    if not (isinstance(value, str) and value.strip().endswith("%")):
        return parse_number(value, decimal_mark, currency, whose)
    number = parse_number(value.strip()[:-1], decimal_mark, currency, whose)
    if number is None:
        raise CellError("This is not a number")
    return Share(number.scaleb(-2))


# --- Dates --------------------------------------------------------------------

_NUMERIC_DATE = re.compile(r"(\d{1,4})[/.\-](\d{1,2})[/.\-](\d{1,4})")
_TIME = re.compile(
    r"[T\s]+\d{1,2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?\s*(?:[AaPp]\.?[Mm]\.?)?\s*(Z|[+-]\d{2}:?\d{2})?$"
)
_NAMED_FORMATS = (
    "%d %b %Y",
    "%d %B %Y",
    "%b %d %Y",
    "%B %d %Y",
    "%Y %b %d",
    "%d %b %y",
    "%d %B %y",
)


def _full_year(year: int, digits: int, today: date) -> int:
    if digits == 4:
        return year
    if digits != 2:
        raise CellError("The year in this date is not clear")
    return 2000 + year if 2000 + year <= today.year + 1 else 1900 + year


def _short_date(text: str) -> tuple[int, int, str] | None:
    """The two leading numbers of a date such as 03/04/2026."""
    match = _NUMERIC_DATE.fullmatch(_TIME.sub("", text.strip()))
    if match is None or len(match.group(1)) > 2:
        return None
    return int(match.group(1)), int(match.group(2)), match.group(3)


def _day(moment: datetime, timezone: ZoneInfo) -> date:
    try:
        return moment.astimezone(timezone).date()
    except OverflowError:
        raise CellError("There is no such date") from None


def parse_date(value: Cell, date_format: str, timezone: ZoneInfo, today: date) -> date | None:
    if is_blank(value) or _is_empty_word(value):
        return None
    if isinstance(value, datetime):
        found = _day(value, timezone) if value.tzinfo else value.date()
    elif isinstance(value, date):
        found = value
    elif isinstance(value, time | timedelta):
        raise CellError("This is a time, not a date")
    elif isinstance(value, bool | int | float):
        raise CellError("This is a number, not a date. Format the column as a date")
    else:
        found = _parse_date_text(value.strip(), date_format, timezone, today)
    if found.year < 1970:
        raise CellError("This date is before 1970")
    return found


def _parse_date_text(text: str, date_format: str, timezone: ZoneInfo, today: date) -> date:
    time = _TIME.search(text)
    if time and time.group(1):
        try:
            return _day(datetime.fromisoformat(text.replace(" ", "T", 1)), timezone)
        except ValueError:
            raise CellError("This date and time could not be read") from None
    day_text = _TIME.sub("", text)

    match = _NUMERIC_DATE.fullmatch(day_text)
    if match:
        first, second, third = match.groups()
        try:
            if len(first) == 4:
                return date(int(first), int(second), int(third))
            year = _full_year(int(third), len(third), today)
            if date_format == "mdy":
                return date(year, int(first), int(second))
            return date(year, int(second), int(first))
        except ValueError as problem:
            if isinstance(problem, CellError):
                raise
            order = "month first" if date_format == "mdy" else "day first"
            hint = "" if len(first) == 4 else f" when read {order}"
            raise CellError(f"There is no such date{hint}") from None

    words = " ".join(re.sub(r"[,\-/.]", " ", day_text).split())
    for named in _NAMED_FORMATS:
        try:
            return datetime.strptime(words, named).date()
        except ValueError:
            continue
    raise CellError("This is not a date")


# --- Questions ----------------------------------------------------------------


def _long_date(day: date) -> str:
    return f"{day.day} {day:%B %Y}"


def settle_date_format(values: Iterable[Cell], today: date) -> tuple[str | None, dict | None]:
    """Returns (format, None) when the file proves it, else (None, question)."""
    day_first = month_first = False
    example: str | None = None
    for value in values:
        if not isinstance(value, str):
            continue
        parts = _short_date(value)
        if parts is None:
            continue
        first, second, _ = parts
        if first > 12 and second <= 12:
            day_first = True
        elif second > 12 and first <= 12:
            month_first = True
        elif first != second and example is None and first and second:
            example = value
    if day_first and not month_first:
        return "dmy", None
    if month_first and not day_first:
        return "mdy", None
    if not (day_first and month_first) and example is None:
        return "dmy", None  # every date reads the same either way
    if example is None:
        return None, _date_question(
            None, "Some dates only work day first, others only month first."
        )
    first, second, year_text = _short_date(example)
    year = _full_year(int(year_text), len(year_text), today)
    return None, _date_question(
        (example, _long_date(date(year, second, first)), _long_date(date(year, first, second))),
        "The dates in this file can be read two ways.",
    )


def _date_question(example: tuple[str, str, str] | None, prompt: str) -> dict[str, Any]:
    if example:
        raw, as_dmy, as_mdy = example
        prompt = f"{prompt} What is {raw}?"
        labels = (f"{as_dmy} (day first)", f"{as_mdy} (month first)")
    else:
        prompt = f"{prompt} Which is right? Rows that do not fit will be listed."
        labels = ("Day first", "Month first")
    return {
        "field": "date_format",
        "prompt": prompt,
        "options": [
            {"value": "dmy", "label": labels[0]},
            {"value": "mdy", "label": labels[1]},
        ],
    }


def settle_decimal_mark(
    values: Iterable[Cell], currency: str | None
) -> tuple[str | None, dict | None]:
    """The currency is None when each row can have its own."""
    point = comma = False
    example: tuple[str, Decimal, Decimal] | None = None
    for value in values:
        if not isinstance(value, str) or not re.search(r"[.,]", value):
            continue
        try:
            text, _ = _clean_number(value.strip().removesuffix("%"), currency)
        except CellError:
            continue
        with_point, with_comma = _read_with_mark(text, "."), _read_with_mark(text, ",")
        if with_point is not None and with_comma is None:
            point = True
        elif with_comma is not None and with_point is None:
            comma = True
        elif with_point is not None and with_point != with_comma and example is None:
            example = (value.strip(), with_point, with_comma)
    if comma and not point:
        return ",", None
    if point and not comma:
        return ".", None
    if not (point and comma) and example is None:
        return ".", None
    prompt = "The numbers in this file can be read two ways."
    labels = ["Decimal point, as in 1,234.50", "Decimal comma, as in 1.234,50"]
    if example:
        raw, with_point, with_comma = example
        prompt = f"{prompt} How much is {raw}?"
        labels = [
            f"{with_point:,f} (decimal point)",
            f"{with_comma:,f} (decimal comma)",
        ]
    return None, {
        "field": "decimal_mark",
        "prompt": prompt,
        "options": [{"value": ".", "label": labels[0]}, {"value": ",", "label": labels[1]}],
    }


def latest_allowed(today: date) -> date:
    """One day of slack, for companies ahead of the server's time zone."""
    return today + timedelta(days=1)
