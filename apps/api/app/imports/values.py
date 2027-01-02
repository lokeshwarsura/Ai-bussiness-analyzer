"""Whether the cells of a column can be what its heading suggests.

This only takes a suggestion away. It never chooses between two columns.
"""

from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import Decimal
from typing import Any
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


def number_in(cell: Cell) -> Decimal | None:
    """The number in a cell, or None if it holds something else."""
    try:
        return _number(cell)
    except CellError:
        return None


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


def _quantity(cell: Cell) -> None:
    for mark in (".", ","):
        try:
            parsing.parse_quantity(cell, mark)
            return
        except CellError:
            continue
    raise CellError("This is not a number")


_READERS = (
    {"date": _date, "currency": parsing.as_currency}
    | dict.fromkeys(_NUMBERS, _number)
    | {"quantity": _quantity}
)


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


def nearly_all_fit(kind: str, cells: Iterable[Cell]) -> bool:
    """For a column whose name says nothing. A few odd cells can be in any column."""
    filled = [cell for cell in cells if not is_blank(cell)]
    return sum(fits_one(kind, cell) for cell in filled) >= NEARLY_ALL * max(1, len(filled))


def is_total(cells: Iterable[Cell]) -> bool:
    """A row that adds up the ones above it, as reports have at the end."""
    return any(
        isinstance(cell, str) and cell.strip().rstrip(":").lower() in _TOTAL_WORDS for cell in cells
    )


def agree(rows: Sequence[tuple[Cell, ...]], expected: Callable[..., Decimal]) -> bool:
    """Whether the last cell is what `expected` makes of the others, in nearly every
    row. The first cell is a quantity."""
    known = good = 0
    for cells in rows:
        try:
            *given, total = (_number(cell) for cell in cells)
        except CellError:
            continue
        if None in (*given, total):
            continue
        known += 1
        # A price rounded to cents is off by at most half a cent for each unit.
        good += abs(expected(*given) - total) <= Decimal("0.01") * max(1, abs(given[0]))
    return known > 0 and good >= NEARLY_ALL * known


def multiply(rows: Sequence[tuple[Cell, Cell, Cell]]) -> bool:
    """Whether the third cell is the first times the second, in nearly every row."""
    return agree(rows, lambda quantity, price: quantity * price)


def several_units(cells: Iterable[Cell]) -> bool:
    """Whether some row has more than one unit."""
    for cell in cells:
        try:
            value = _number(cell)
        except CellError:
            continue
        if value is not None and abs(value) not in (0, 1):
            return True
    return False


def typed_value(kind: str, text: str) -> Any:
    """What a person typed for every row of a file."""
    if kind != "quantity":
        return text
    value = _number(text)
    if value is None or value <= 0:
        raise CellError("Type a number above zero")
    return value
