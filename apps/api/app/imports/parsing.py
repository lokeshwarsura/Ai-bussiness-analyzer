"""Turns cells into exact values, or explains why it cannot.

Nothing here guesses. `03/04/2026` and `1,234` each have two readings, so the
functions at the bottom look for proof in the rest of the file and return a
question for the user when there is none.
"""

import math
import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, InvalidOperation
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

Cell = str | int | float | datetime | date | time | timedelta | bool | None

MAX_REF = 200
MAX_TEXT = 200
MAX_BODY = 10_000
MAX_DECIMALS = 20
MAX_MAGNITUDE = Decimal(10) ** 15

# What systems and people write where there is nothing.
_NOTHING = {
    *("n/a", "n.a.", "n.a", "null", "none", "nan", "nil", "(null)", "(blank)", "(none)"),
    *("-", "--", "---", "\u2013", "\u2014", "#n/a"),
}
# In a text "NA" can be North America.
_EMPTY_WORDS = _NOTHING | {"na"}
# What a spreadsheet shows where a formula failed.
_FAILED = {"#ref!", "#value!", "#div/0!", "#name?", "#num!", "#null!"}

_SYMBOLS: dict[str, set[str]] = {
    # The longer ones first, because "$" is also at the end of "US$".
    "us$": {"USD"},
    "au$": {"AUD"},
    "a$": {"AUD"},
    "ca$": {"CAD"},
    "c$": {"CAD"},
    "nz$": {"NZD"},
    "hk$": {"HKD"},
    "s$": {"SGD"},
    "r$": {"BRL"},
    "₹": {"INR"},
    "rs.": {"INR", "PKR", "LKR", "NPR"},
    "rs": {"INR", "PKR", "LKR", "NPR"},
    "$": {"USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN"},
    "€": {"EUR"},
    "£": {"GBP"},
    "¥": {"JPY", "CNY"},
    "\uffe5": {"JPY", "CNY"},
    "円": {"JPY"},
    "元": {"CNY"},
    "₨": {"INR", "PKR", "LKR", "NPR"},
    "रु": {"INR", "NPR"},
    "₩": {"KRW"},
    "₺": {"TRY"},
    "₽": {"RUB"},
    "₴": {"UAH"},
    "₦": {"NGN"},
    "₱": {"PHP"},
    "₫": {"VND"},
    "₪": {"ILS"},
    "฿": {"THB"},
    "৳": {"BDT"},
    "zł": {"PLN"},
    "kč": {"CZK"},
    "kr.": {"SEK", "NOK", "DKK", "ISK"},
    "kr": {"SEK", "NOK", "DKK", "ISK"},
    "rm": {"MYR"},
    "rp": {"IDR"},
}

SIGNS = frozenset(_SYMBOLS)


def _in_windows_text(sign: str) -> bool:
    try:
        return bool(sign.encode("cp1252"))
    except UnicodeEncodeError:
        return False


def _with_a_sign(*, kept: bool) -> set[str]:
    signs = (sign for sign in _SYMBOLS if len(sign) == 1 and _in_windows_text(sign) is kept)
    return {currency for sign in signs for currency in _SYMBOLS[sign]}


# The usual CSV of Excel is Windows text. It has no sign for these, and writes "? 120.50".
_LOSES_ITS_SIGN = _with_a_sign(kept=False) - _with_a_sign(kept=True)
LOST_SIGN = re.compile(r"^[-+(\s]*\?\s*[-+(]?\s*\.?\d")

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


# Signs without any ink, which web pages put into names and numbers. The joiners stay,
# because they belong to the spelling of Indian and Persian words.
_INVISIBLE = {
    *(0x00AD, 0x200B, 0x200E, 0x200F, 0x2060, 0xFEFF),
    *range(0x202A, 0x202F),
    *range(0x2066, 0x206A),
}
# Japanese and Chinese keyboards also have wide letters and digits.
_PLAIN = dict.fromkeys(_INVISIBLE) | {0xFF01 + place: 0x21 + place for place in range(94)}


def _seen(value: str) -> str:
    """The cell as a person sees it. Some systems write ="0012" to keep the zeros."""
    if not value.isascii():
        value = value.translate(dict.fromkeys(_INVISIBLE))
    value = value.strip()
    if len(value) > 2 and value.startswith('="') and value.endswith('"'):
        value = value[2:-1].strip()
    return value


def is_blank(value: Cell) -> bool:
    return value is None or (
        isinstance(value, str) and not (value.strip() if value.isascii() else _seen(value))
    )


def _bare(value: str) -> str:
    """Letters and digits in their usual width. The apostrophe is how a spreadsheet
    marks a text."""
    text = _seen(value)
    if not text.isascii():
        text = text.translate(_PLAIN)
    return text[1:] if text.startswith("'") else text


def as_body(value: Cell, limit: int = MAX_BODY) -> str | None:
    """A text in which every word counts, such as a review or a heading."""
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
        # One accent can be written in two ways.
        text = unicodedata.normalize("NFC", " ".join(_seen(str(value)).split()))
    if len(text) > limit:
        raise CellError(f"This is longer than {limit:,} characters")
    return text or None


def as_text(value: Cell, limit: int = MAX_TEXT) -> str | None:
    text = as_body(value, limit)
    return None if text and text.lower() in _NOTHING | _FAILED else text


_MARKED_AS_TEXT = re.compile(r"'[\w./\-]*")


def as_ref(value: Cell) -> str | None:
    text = as_body(value, MAX_REF)
    if text is None:
        return None
    if not text.isascii():
        text = text.translate(_PLAIN)
    if _MARKED_AS_TEXT.fullmatch(text):
        text = text[1:]
    if not text or text.lower() in _EMPTY_WORDS | _FAILED:
        return None
    if re.fullmatch(r"\d(\.\d+)?[eE]\+\d+", text):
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


_GROUPED = re.compile(r"(?:\d+|\d{1,3}(?:,\d{2,3})*,\d{3})?(?:\.\d*)?")
# The size of each unit, in the smallest of its measure.
_MEASURES: tuple[dict[str, str], ...] = (
    dict.fromkeys(("no", "nos", "pc", "pcs", "pce", "piece", "pieces"), "pcs")
    | dict.fromkeys(("unit", "units", "ea", "each", "stk", "stück", "un", "und"), "pcs")
    | dict.fromkeys(("dozen", "doz", "dz"), "dozen"),
    dict.fromkeys(("g", "gm", "gms", "gr", "gram", "grams"), "g")
    | dict.fromkeys(("kg", "kgs", "kilo", "kilos", "kilogram", "kilograms"), "kg")
    | dict.fromkeys(("mt", "ton", "tons", "tonne", "tonnes"), "t")
    | dict.fromkeys(("qtl", "quintal", "quintals"), "quintal")
    | dict.fromkeys(("lb", "lbs"), "lb")
    | {"oz": "oz"},
    dict.fromkeys(("ml", "mls"), "ml")
    | dict.fromkeys(("l", "lt", "ltr", "ltrs", "litre", "litres", "liter", "liters"), "l"),
    dict.fromkeys(("cm", "cms"), "cm")
    | dict.fromkeys(("m", "mtr", "mtrs", "metre", "metres", "meter", "meters"), "m")
    | dict.fromkeys(("ft", "feet", "foot"), "ft"),
    dict.fromkeys(("sqft", "sft"), "sqft") | {"sqm": "sqm"},
    *({name: name, f"{name}s": name} for name in ("box", "pack", "bag", "bottle", "pair", "set")),
    *({name: name, f"{name}s": name} for name in ("roll", "carton", "case", "can", "packet")),
    *({name: name, f"{name}s": name} for name in ("jar", "tin", "strip", "bundle", "pkt", "ctn")),
    {"boxes": "box", "btl": "bottle", "btls": "bottle"},
)
_UNITS = {word: name for measure in _MEASURES for word, name in measure.items()}
_WITH_UNIT = re.compile(r"(.*[\d.)])\s*([^\W\d_]+)\.?", re.S)
_PER_UNIT = re.compile(r"(?<=[\d.])(?:/|per)([^\W\d_]+)\.?$", re.I)


def _strip_currency(text: str, currency: str | None, whose: str) -> str:
    """Without a currency to compare with, any known one is taken off."""
    if re.match(r"[Rr](?=[\d.])", text) and currency in (None, "ZAR"):
        return text[1:]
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
    if re.match(r"\?[-+(]?\.?\d", text):
        if currency and currency not in _LOSES_ITS_SIGN:
            raise CellError(
                "The sign of the currency was lost when this file was saved. Save it again as "
                "CSV UTF-8 or as .xlsx"
            )
        return text[1:]
    code = re.match(r"[A-Za-z]{3}(?=[\d.,(-])", text) or re.search(r"(?<=[\d)])[A-Za-z]{3}$", text)
    if code:
        name = code.group(0).upper()
        if name not in _CURRENCIES:
            return text
        if currency and name != currency:
            raise CellError(f"This is in {name}, but {whose} {currency}")
        return text[: code.start()] + text[code.end() :]
    return text


def _clean_number(text: str, currency: str | None, whose: str = UPLOAD_IS) -> tuple[str, bool]:
    text = re.sub(r"[\s\u00a0\u202f\u2009'’]", "", _bare(text))
    text = text.replace("\u2212", "-").replace("\u2013", "-")
    # In India an amount ends with /- so that nobody can add a digit.
    text = re.sub(r"(?<=[\d.])/[-=]$", "", text)
    if (unit := _PER_UNIT.search(text)) and unit.group(1).lower() in _UNITS:
        text = text[: unit.start()]
    text, negative = _without_sign(text)
    bare = _strip_currency(text, currency, whose)
    if bare != text and not negative:
        bare, negative = _without_sign(bare)
    return bare, negative


def _without_sign(text: str) -> tuple[str, bool]:
    """Brackets, a minus sign, or both of them say once that it is below zero."""
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1]
    if text.startswith("-"):
        return text[1:], True
    if text.endswith("-"):
        return text[:-1], True
    if text.startswith("+") and not negative:
        text = text[1:]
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
    if _says_nothing(value):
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


def _says_nothing(value: Cell) -> bool:
    """For a number or a day. There a failed formula is no empty cell."""
    if not isinstance(value, str):
        return value is None
    text = _bare(value).lower()
    if text in _FAILED:
        raise CellError("A formula of the spreadsheet failed here")
    return not text or text in _EMPTY_WORDS


def unit_of(value: Cell) -> tuple[str, str] | None:
    """(the number, its unit) of a quantity such as "2 kg"."""
    found = _WITH_UNIT.fullmatch(_bare(value)) if isinstance(value, str) else None
    if found is None or (unit := _UNITS.get(found.group(2).lower())) is None:
        return None
    return found.group(1), unit


def parse_quantity(
    value: Cell, decimal_mark: str, currency: str | None = None, whose: str = UPLOAD_IS
) -> Decimal | None:
    """How many, also when the cell says of what: "2 Nos" or "2.5 kg"."""
    found = unit_of(value)
    return parse_number(found[0] if found else value, decimal_mark, currency, whose)


def mixed_units(cells: Iterable[Cell]) -> tuple[str, str] | None:
    """Two units of one measure, such as g and kg. Their numbers do not add up. Pieces
    of one thing and kilos of another are no worse than in a file that hides it."""
    used = {found[1] for cell in cells if (found := unit_of(cell))}
    for measure in _MEASURES:
        both = sorted(used.intersection(measure.values()))
        if len(both) > 1:
            return both[0], both[1]
    return None


def parse_discount(value: Cell, decimal_mark: str, currency: str, whose: str) -> Any:
    """An amount, or a share when the cell says so with a % sign."""
    if not (isinstance(value, str) and value.strip().endswith("%")):
        return parse_number(value, decimal_mark, currency, whose)
    number = parse_number(value.strip()[:-1], decimal_mark, currency, whose)
    if number is None:
        raise CellError("This is not a number")
    return Share(number.scaleb(-2))


# --- Dates --------------------------------------------------------------------

_NUMERIC_DATE = re.compile(r"(\d{1,4})\s*[/.\-]\s*(\d{1,2})\s*[/.\-]\s*(\d{1,4})\.?")
_TOGETHER = re.compile(r"((?:19|20)\d\d)(\d\d)(\d\d)")
_EAST_ASIAN = re.compile(r"(\d{4})\s*年\s*(\d{1,2})\s*月\s*(\d{1,2})\s*日?")
_CLOCK = re.compile(
    r"(?:^|T|[\s,]+)(\d{1,2}):(\d{2})(?::(\d{2})(?:[.,]\d+)?)?"
    r"(?:\s*([ap])\.?m\.?(?![a-z]))?"
    r"(?:\s*((?:UTC|GMT)?\s*[+-]\d{1,2}(?::?\d{2})?|[a-z]{1,5})(?![a-z\d]))?"
    r"(?:\s*UTC)?(?:\s*\([^)]*\))?(?=$|[\s,])",
    re.I,
)
# A time such as 10.20, which is only one after a whole date.
_CLOCK_WITH_DOT = re.compile(r"[\s,]+(\d{1,2})\.(\d{2})(?:\.(\d{2}))?$")
# In minutes. Others, such as IST, are the time of several countries.
_ZONES = {
    **{"z": 0, "utc": 0, "gmt": 0, "cet": 60, "cest": 120, "jst": 540},
    **{"est": -300, "edt": -240, "pst": -480, "pdt": -420},
}
_MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january januar janv janvier enero ene janeiro gennaio gen januari जनवरी",
            "feb february februar fevr fevrier fev febrero fevereiro febbraio februari फरवरी",
            "mar march marz mars marzo marco maart mrt मार्च",
            "apr april avr avril abr abril aprile अप्रैल",
            "may mai mayo maio maggio mag mei मई",
            "jun june juni juin junio junho giugno giu जून",
            "jul july juli juil juillet julio julho luglio lug जुलाई",
            "aug august aout ago agosto augustus अगस्त",
            "sep sept september septembre septiembre setembro settembre set सितंबर सितम्बर",
            "oct october okt oktober octobre octubre outubro out ottobre ott अक्टूबर अक्तूबर",
            "nov november novembre noviembre novembro नवंबर नवम्बर",
            "dec december dez dezember decembre dic diciembre dezembro dicembre दिसंबर दिसम्बर",
        ),
        start=1,
    )
    for name in names.split()
}
_WEEKDAYS = {
    *("mon", "tue", "tues", "wed", "thu", "thur", "thurs", "fri", "sat", "sun"),
    *("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"),
}
_BESIDE_A_DAY = _WEEKDAYS | {"st", "nd", "rd", "th", "er", "of", "de", "del", "the", "at"}
_BETWEEN = r"\s,\-/.'’"
_DIGITS_END = re.compile(rf"(?<=\d)(?=[^\d{_BETWEEN}])|(?<=[^\d{_BETWEEN}])(?=\d)")

_Clock = tuple[int, int, int, int | None]


def _full_year(year: int, digits: int) -> int:
    if digits == 4:
        return year
    if digits != 2:
        raise CellError("The year in this date is not clear")
    return 2000 + year if year < 70 else 1900 + year


def _plain_word(word: str) -> str:
    apart = unicodedata.normalize("NFKD", word.casefold())
    return "".join(letter for letter in apart if not "\u0300" <= letter <= "\u036f")


def _offset(zone: str | None) -> int | None:
    """In minutes, or None if the cell does not say it for sure."""
    if not zone:
        return None
    known = _ZONES.get(zone.lower())
    if known is not None:
        return known
    found = re.search(r"([+-])(\d{1,2}):?(\d{2})?$", zone)
    if found is None:
        return None
    minutes = int(found.group(2)) * 60 + int(found.group(3) or 0)
    return -minutes if found.group(1) == "-" else minutes


def _apart(text: str) -> tuple[str, _Clock | None]:
    """The day and the time of a cell. Each can come first."""
    found = _CLOCK.search(text)
    if found is None:
        found = _CLOCK_WITH_DOT.search(text)
        if found is None or not re.search(r"\d\D+\d", text[: found.start()]):
            return text.strip(), None
        hour, minute, second = found.groups()
        half = zone = None
        end = found.end()
    else:
        hour, minute, second, half, zone = found.groups()
        end = found.end()
        if zone and _plain_word(zone) in _MONTHS.keys() | _BESIDE_A_DAY:
            zone, end = None, found.start(5)
    clock = int(hour), int(minute), int(second or 0)
    if half:
        clock = clock[0] % 12 + (12 if half in "pP" else 0), *clock[1:]
    if clock[0] > 23 or clock[1] > 59 or clock[2] > 60:
        raise CellError("This date and time could not be read")
    day = f"{text[: found.start()]} {text[end:]}".strip(" ,")
    return day, (*clock[:2], min(clock[2], 59), _offset(zone))


def _short_date(text: str) -> tuple[int, int, str] | None:
    """The two leading numbers of a date such as 03/04/2026."""
    try:
        match = _NUMERIC_DATE.fullmatch(_apart(_bare(text))[0])
    except CellError:
        return None
    if match is None or len(match.group(1)) > 2:
        return None
    return int(match.group(1)), int(match.group(2)), match.group(3)


def _day(moment: datetime, timezone: ZoneInfo) -> date:
    try:
        return moment.astimezone(timezone).date()
    except OverflowError:
        raise CellError("There is no such date") from None


def parse_date(value: Cell, date_format: str, timezone: ZoneInfo, today: date) -> date | None:
    if _says_nothing(value):
        return None
    if isinstance(value, datetime):
        found = _day(value, timezone) if value.tzinfo else value.date()
    elif isinstance(value, date):
        found = value
    elif isinstance(value, time | timedelta):
        raise CellError("This is a time, not a date")
    elif isinstance(value, bool | int | float):
        together = "" if isinstance(value, bool) else f"{value:.0f}"
        if not _TOGETHER.fullmatch(together):
            raise CellError("This is a number, not a date. Format the column as a date")
        found = _parse_date_text(together, date_format, timezone)
    else:
        found = _parse_date_text(_bare(value), date_format, timezone)
    if found.year < 1970:
        raise CellError("This date is before 1970")
    return found


@lru_cache(maxsize=8192)  # a file has the same days again and again
def _parse_date_text(text: str, date_format: str, timezone: ZoneInfo) -> date:
    day_text, clock = _apart(text)
    if not day_text:
        raise CellError("This is a time, not a date")
    day = _read_day(day_text, date_format)
    if clock is None or clock[3] is None:
        return day
    try:
        zone = _offset_zone(clock[3])
        return _day(datetime(day.year, day.month, day.day, *clock[:3], tzinfo=zone), timezone)
    except ValueError:
        raise CellError("This date and time could not be read") from None


def _offset_zone(minutes: int) -> timezone:
    return timezone(timedelta(minutes=minutes))


def _read_day(text: str, date_format: str) -> date:
    numeric = _NUMERIC_DATE.fullmatch(text)
    year_first = _TOGETHER.fullmatch(text) or _EAST_ASIAN.fullmatch(text)
    hint = ""
    try:
        if year_first or (numeric and len(numeric.group(1)) == 4):
            return date(*map(int, (year_first or numeric).groups()))
        if numeric:
            first, second, third = numeric.groups()
            year = _full_year(int(third), len(third))
            hint = " when read month first" if date_format == "mdy" else " when read day first"
            if date_format == "mdy":
                return date(year, int(first), int(second))
            return date(year, int(second), int(first))
        named = _with_a_name(text)
        if named:
            return date(*named)
    except CellError:
        raise
    except ValueError:
        raise CellError(f"There is no such date{hint}") from None
    raise CellError("This is not a date")


def _with_a_name(text: str) -> tuple[int, int, int] | None:
    """The year, month and day of a date such as 13th April 2026."""
    parts = re.split(rf"[{_BETWEEN}]+", _DIGITS_END.sub(" ", text))
    parts = [part for part in map(_plain_word, parts) if part and part not in _BESIDE_A_DAY]
    months = [_MONTHS[part] for part in parts if part in _MONTHS]
    numbers = [part for part in parts if part.isdecimal()]
    if len(parts) != 3 or len(months) != 1 or len(numbers) != 2:
        return None
    day, year = numbers[::-1] if len(numbers[0]) == 4 else numbers
    return _full_year(int(year), len(year)), months[0], int(day)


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
    year = _full_year(int(year_text), len(year_text))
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
