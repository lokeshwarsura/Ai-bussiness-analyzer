"""What the rows of a file say together, before each of them is read by itself."""

import re
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Sequence
from typing import Any

from app.imports.datasets import no_sale, says_kinds
from app.imports.parsing import Cell, as_body, is_blank
from app.imports.values import is_total

Rows = Collection[tuple[int, list[Cell]]]

# Fewer rows than one in this many are mistakes, which are listed. More are a habit.
SOME = 20
_GOODS = ("line_number", "product", "product_name", "category")
_WHOLE = re.compile(r"\d+\.0")


def repeats_headings(cells: Sequence[Cell], headers: list[str]) -> bool:
    """Reports print the headings again at the top of each page."""
    same = 0
    for cell, header in zip(cells, headers, strict=True):
        if is_blank(cell):
            continue
        text = (as_body(cell) or "")[:120] if isinstance(cell, str) else None
        # A second column called Date has become "Date (2)".
        if text is None or not (header == text or header.startswith(f"{text} (")):
            return False
        same += 1
    return same > 1


def turned_into_numbers(cells: Iterable[Cell]) -> bool:
    """Whether every ID ends with .0, as in a column of numbers with an empty cell."""
    filled = [cell.strip() for cell in cells if isinstance(cell, str) and not is_blank(cell)]
    return bool(filled) and all(map(_WHOLE.fullmatch, filled))


def settle_blanks(
    rows: Rows, headers: list[str], position: dict[str, int], blank_is: str | None
) -> dict[str, Any] | None:
    """An order number can stand on the first line of its order only, and a day above
    all of its sales. That looks like a number that is missing, so a person says which."""
    key = "order_id" if "order_id" in position else "order_date"
    if key not in position:
        return None
    column, day = position[key], position.get("order_date")
    goods = [position[name] for name in _GOODS if name in position]
    above: list[Cell] | None = None
    empty: list[int] = []
    for number, cells in rows:
        if not is_blank(cells[column]):
            if not repeats_headings(cells, headers):
                above = cells
        elif above is None or all(is_blank(cells[place]) for place in goods) or is_total(cells):
            continue
        elif blank_is == "above":
            cells[column] = above[column]
            if day is not None and is_blank(cells[day]):
                cells[day] = above[day]
        else:
            empty.append(number)
    if blank_is is None and len(empty) > 1 and len(empty) * SOME >= len(rows):
        what = "belongs to the order" if key == "order_id" else "has the date"
        lacking = "order number" if key == "order_id" else "date"
        return {
            "field": "blank_is",
            "prompt": f"In {len(empty):,} of {len(rows):,} rows, {headers[column]} is empty. "
            f"Row {empty[0]} is the first. What does that mean?",
            "options": [
                {"value": "above", "label": f"Each {what} above it"},
                {"value": "missing", "label": f"The {lacking} is missing. Leave these rows out"},
            ],
        }
    if key == "order_id" and day is not None:
        _one_day_for_an_order(rows, column, day)
    return None


def _one_day_for_an_order(rows: Rows, order: int, day: int) -> None:
    """All lines of an order have its date, so it is enough that one of them says it."""
    lacking = [cells for _, cells in rows if is_blank(cells[day]) and not is_blank(cells[order])]
    if not lacking:
        return
    days: dict[str, Cell] = {}
    for _, cells in rows:
        if not is_blank(cells[order]) and not is_blank(cells[day]):
            days.setdefault(str(cells[order]).strip(), cells[day])
    for cells in lacking:
        cells[day] = days.get(str(cells[order]).strip())


def says_no_sale(
    rows: Rows, headers: list[str], used: Collection[str]
) -> dict[str, dict[int, str]]:
    """For each column that nobody uses: the rows in which it says that something was
    sent back or cancelled, with its word for it."""
    found: dict[str, dict[int, str]] = defaultdict(dict)
    places = [
        (place, header)
        for place, header in enumerate(headers)
        if header not in used and says_kinds(header)
    ]
    for number, cells in rows if places else ():
        for place, header in places:
            if no_sale(header, cells[place]):
                found[header][number] = str(cells[place]).strip()[:40]
    return found


def name_no_sales(said: dict[str, dict[int, str]], counted: Collection[int]) -> list[str]:
    """A warning for each of those columns, about the rows that count as sales."""
    notes = []
    for header, by_row in said.items():
        words = Counter(word for number, word in by_row.items() if number in counted)
        if not words:
            continue
        many = words.total()
        listed = " or ".join(f"“{word}”" for word, _ in words.most_common(3))
        where, what = f"In {many:,} rows", "they count as sales. If they"
        if many == 1:
            where, what = "In 1 row", "the row counts as a sale. If it"
        notes.append(
            f"{where}, {header} says {listed}, and {what} should not, choose {header} as the "
            "Order status."
        )
    return notes
