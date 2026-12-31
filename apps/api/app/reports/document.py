"""What a report says, before it is a PDF or a workbook.

Both files are written from the same document, so they cannot disagree.
"""

import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from app.metrics.figure import Figure, Provenance
from app.reports import amounts

Kind = Literal[
    "text", "date", "money", "estimate", "count", "ratio", "whole_ratio", "change", "multiple"
]
Cell = str | Decimal | int | date | None
"""None is a value that is not available."""

# Marks that turn the direction of text, so that it reads as something else.
_TURNS = {*map(chr, range(0x202A, 0x202F)), *map(chr, range(0x2066, 0x206A))}

MISSING = "Not available"
DEMO = "Demo company. Every figure in this report is invented."


@dataclass(frozen=True)
class Column:
    title: str
    kind: Kind = "text"
    only_in_workbook: bool = False


@dataclass(frozen=True)
class Table:
    title: str
    columns: list[Column] = field(default_factory=list)
    rows: list[tuple[Cell, ...]] = field(default_factory=list)
    total: int = 0
    """How many rows there are. The document can hold fewer."""
    origin: Provenance | None = None
    notes: list[str] = field(default_factory=list)
    reason: str | None = None
    """Why there are no rows."""
    chart: tuple[int, int] | None = None
    """The columns of the day and the amount, for a table that is drawn."""
    names: int = 1
    """How many of the first columns say what a row is about."""
    people: bool = False
    """Whether each row is about one customer. Such rows stay in the company."""


@dataclass(frozen=True)
class Evidence:
    figure: Figure
    about: tuple[str, ...] = ()
    """The products or the channel that it is about."""

    @property
    def label(self) -> str:
        return self.figure.label + (f" ({', '.join(self.about)})" if self.about else "")


@dataclass(frozen=True)
class Group:
    """The figures behind one sentence."""

    title: str
    evidence: list[Evidence]


@dataclass(frozen=True)
class Section:
    title: str
    figures: list[Figure] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    """A report shows these in a table. They are here for their origins."""

    @property
    def origins(self) -> list[tuple[str, Provenance]]:
        """What the figures are called, and where they come from."""
        return [
            *((figure.label, figure.provenance) for figure in self.figures),
            *((table.title, table.origin) for table in self.tables if table.origin),
            *(
                (item.label, item.figure.provenance)
                for group in self.groups
                for item in group.evidence
            ),
        ]


@dataclass(frozen=True)
class Document:
    company: str
    currency: str
    is_demo: bool
    start: date | None
    end: date | None
    made_at: datetime
    """In the company's time zone."""
    timezone: str
    sections: list[Section]


def clean(text: str) -> str:
    """Text from an upload on one line, without what neither file can hold."""
    letters = (
        " " if letter.isspace() else letter
        for letter in text
        if letter.isspace()
        or (unicodedata.category(letter) not in ("Cc", "Cs") and letter not in _TURNS)
    )
    return " ".join("".join(letters).split())


def shown_dates(document: Document) -> str:
    if document.start is None or document.end is None:
        return "All data"
    return amounts.between(document.start, document.end)
