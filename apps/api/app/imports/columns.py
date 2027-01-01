"""The columns of a file and its first rows, with everything about them found out once.

Six types ask about the same columns, and a file can have hundreds of them.
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from functools import cached_property
from typing import Any

from app.imports.names import name_within, same_name, words
from app.imports.parsing import is_blank
from app.imports.values import fits

Cells = Sequence[Sequence[Any]]

# A single word in the plural is how many there were, unless it is a sum or a day.
_CAN_BE_SEVERAL = {"money", "quantity", "count", "rating", "date"}


def is_called(header: str, names: Iterable[str]) -> bool:
    """Whether a heading is one of these names, or nearly one."""
    within = name_within(header)
    return any(same_name(header, name) or name_within(name)[0] in within for name in names)


class Columns:
    def __init__(self, headers: list[str], rows: Cells = ()) -> None:
        self.headers = headers
        self.rows = rows
        self._place = {header: place for place, header in reversed([*enumerate(headers)])}
        self._cells: dict[str, list[Any]] = {}
        self._fits: dict[tuple[str, str], bool] = {}
        self._exact: dict[str, list[str]] = defaultdict(list)
        self._turned: dict[tuple[str, ...], list[str]] = defaultdict(list)
        self._nearly: dict[str, list[str]] = defaultdict(list)
        for header in headers:
            if not (found := words(header)):
                continue
            self._exact["".join(found)].append(header)
            if " of " in header.lower():
                self._turned[tuple(sorted(found))].append(header)
            for name in dict.fromkeys(name_within(header)):
                if name:
                    self._nearly[name].append(header)

    def cells(self, header: str) -> list[Any]:
        if header not in self._cells:
            place = self._place[header]
            self._cells[header] = [cells[place] for cells in self.rows]
        return self._cells[header]

    def fits(self, kind: str, header: str) -> bool:
        if (kind, header) not in self._fits:
            self._fits[kind, header] = fits(kind, self.cells(header))
        return self._fits[kind, header]

    def is_empty(self, header: str) -> bool:
        """An export has many columns that nobody filled in."""
        return bool(self.rows) and all(map(is_blank, self.cells(header)))

    def rows_of(self, *headers: str) -> list[tuple[Any, ...]]:
        return list(zip(*map(self.cells, headers), strict=True))

    def called(self, names: Iterable[str], kind: str, *, nearly: bool = False) -> list[str]:
        """The columns with one of these names that can hold such values. Those with
        the first name come first."""
        found: dict[str, None] = {}
        for name in names:
            if nearly:
                key = name_within(name)[0]
                headers = [*self._nearly.get(key, [])]
                if kind in _CAN_BE_SEVERAL:
                    headers += self._nearly.get(f"*{key}", [])
            else:
                own = words(name)
                headers = [*self._exact.get("".join(own), [])]
                headers += self._turned.get(tuple(sorted(own)), [])
            found |= dict.fromkeys(header for header in headers if self.fits(kind, header))
        return list(found)

    @cached_property
    def words(self) -> set[str]:
        """All words of the headings, also joined as in "sub total"."""
        every = (words(header) for header in self.headers)
        return {word for found in every for word in (*found, "".join(found))}
