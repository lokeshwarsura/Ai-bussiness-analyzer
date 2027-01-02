"""Whether the cells of a column can be what its heading suggests.

This only takes a suggestion away. It never chooses between two columns.
"""

from collections.abc import Iterable, Sequence
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.imports import parsing
from app.imports.parsing import Cell, CellError, is_blank

# Of a column with a fitting name, most cells must fit. The bad ones are then listed
# with their reasons, which helps more than a column that was not found.
MOST = Decimal("0.5")
NEARLY_ALL = Decimal("0.9")
_TOTAL_WORDS = {"total", "totals", "grand total", "sub total", "subtotal", "sub-total"}
_NUMBERS = ("money", "quantity", "count", "rating")
_UTC = ZoneInfo("UTC")


def _number(cell: Cell) -> Decimal | None:
    """The currency and the decimal mark are settled later, so any will do."""
    for mark in (".", ","):
        try:
            value = cell.strip().removesuffix("%") if isinstance(cell, str) else cell
            return parsing.parse_number(value, mark, None)
        except CellError:
            continue
    raise CellError("This is not a number")


def _date(cell: Cell) -> None:
    for order in ("dmy", "mdy"):
        try:
            parsing.parse_date(cell, order, _UTC, date.max)
            return
        except CellError:
            continue
    raise CellError("This is not a date")


_READERS = {"date": _date, "currency": parsing.as_currency} | dict.fromkeys(_NUMBERS, _number)


def fits_one(kind: str, cell: Cell) -> bool:
    try:
        _READERS[kind](cell)
    except CellError:
        return False
    return True


def fits(kind: str, cells: Iterable[Cell]) -> bool:
    if kind not in _READERS:
        return True
    filled = [cell for cell in cells if not is_blank(cell)]
    return sum(fits_one(kind, cell) for cell in filled) >= MOST * len(filled)


def is_total(cells: Iterable[Cell]) -> bool:
    """A row that adds up the ones above it, as reports have at the end."""
    return any(
        isinstance(cell, str) and cell.strip().rstrip(":").lower() in _TOTAL_WORDS for cell in cells
    )


def multiply(rows: Sequence[tuple[Cell, Cell, Cell]]) -> bool:
    """Whether the third cell is the first times the second, in nearly every row."""
    known = good = 0
    for cells in rows:
        try:
            quantity, price, total = (_number(cell) for cell in cells)
        except CellError:
            continue
        if None in (quantity, price, total):
            continue
        known += 1
        # A price rounded to cents is off by at most half a cent for each unit.
        good += abs(quantity * price - total) <= Decimal("0.01") * max(1, abs(quantity))
    return known > 0 and good >= NEARLY_ALL * known
