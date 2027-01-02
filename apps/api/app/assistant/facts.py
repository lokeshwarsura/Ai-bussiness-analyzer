"""What the model gets to see of a look-up, and what stands behind it.

Every value gets a reference, as in `{f12}=₹1,234.00`. The model answers with
`{f12}`, and the check puts the value back. So the model can choose a figure,
but it has no way to write one.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Literal

from app.assistant.number_words import numbers_in
from app.metrics.figure import Comparison, PeriodOut, Provenance
from app.metrics.sales import Dimension
from app.reports import amounts
from app.reports.document import Cell, Column, Evidence, Section, Table, clean

Screen = Literal["sales", "customers", "products", "forecast", "marketing", "actions", "data"]
Names = tuple[tuple[str, ...], ...]
"""Of each group, the answer has to name one."""

LONGEST_NAME = 80
LONGEST_SENTENCE = 600
BASIS = {"previous_period": "in the period before", "last_year": "a year earlier"}
EARLIER = ("before", "earlier", "previous", "previously", "prior", "last year", "year ago")


@dataclass(frozen=True)
class LookUp:
    title: str
    screen: Screen
    period: PeriodOut | None = None
    """The dates that the screen has to show. None if they cannot be chosen there."""
    only: dict[Dimension, tuple[str, str]] = field(default_factory=dict)
    """What it was limited to: the kind, with its name and its key."""
    search: str = ""
    """Its tables have only rows with this in their name."""


@dataclass(frozen=True)
class Fact:
    text: str
    source: LookUp
    label: str | None = None
    """What the figure is. None for a name, a date or a sentence of the app."""
    provenance: Provenance | None = None
    about: Names = ()
    sentence: bool = False
    """A whole one of the app, such as a reason or what a suggestion says. Inside
    another sentence it needs quotation marks."""


def neutral(text: str, longest: int = LONGEST_NAME) -> str:
    """Text from a file or a person, so that it cannot pass for a reference or
    end the quotation it stands in."""
    return _cut(clean(text), longest).translate(str.maketrans('{}"', "()'"))


def _cut(text: str, longest: int) -> str:
    return text if len(text) <= longest else text[: longest - 1].rstrip() + "…"


def _name(text: str) -> str:
    """As an answer shows it. What it has to say must be what it can say."""
    return _cut(clean(text), LONGEST_NAME)


class Facts:
    """Everything that was looked up for one question."""

    def __init__(self, currency: str) -> None:
        self.currency = currency
        self.known: dict[str, Fact] = {}
        self.look_ups: list[LookUp] = []

    def add(self, section: Section, source: LookUp, rows: int) -> str:
        """The section as text for the model."""
        self.look_ups.append(source)
        lines = [f"# {self._plain(source.title, source)}"]
        if source.period:
            dates = amounts.between(source.period.start, source.period.end)
            lines.append(f"Dates: {self.words(dates, source)}")
        for kind, (name, _) in source.only.items():
            lines.append(f"Only the {kind} {self._quoted(name, source)}")
        if source.search:
            lines.append(f"Only names that contain {self._quoted(source.search, source)}")
        lines += [f"- {self._figure(Evidence(item), source)}" for item in section.figures]
        for group in section.groups:
            lines.append(f"\n## {self.sentence(group.title, source)}")
            names = dict.fromkeys(name for item in group.evidence for name in item.about)
            if names:
                lines.append(f"About: {', '.join(self._quoted(name, source) for name in names)}")
            lines += [f"- {self._figure(item, source)}" for item in group.evidence]
        for table in section.tables:
            lines += self._table(table, source, rows)
        lines += self._notes(section.notes, source)
        return "\n".join(lines)

    def words(self, text: str, source: LookUp) -> str:
        """A date, or something else that is not in quotation marks."""
        return self._new(Fact(text, source), text)

    def _new(self, fact: Fact, seen: str) -> str:
        reference = f"f{len(self.known) + 1}"
        self.known[reference] = fact
        return f"{{{reference}}}={seen}"

    def _quoted(
        self, text: str, source: LookUp, longest: int = LONGEST_NAME, sentence: bool = False
    ) -> str:
        """People see the text as it is, the model without what could mislead it."""
        fact = Fact(_cut(clean(text), longest), source, sentence=sentence)
        return self._new(fact, f'"{neutral(text, longest)}"')

    def sentence(self, text: str, source: LookUp) -> str:
        return self._quoted(text, source, LONGEST_SENTENCE, sentence=True)

    def _plain(self, text: str, source: LookUp) -> str:
        """A title of the app. One with a number in it needs a reference as well."""
        if not numbers_in(text):
            return text
        return self._quoted(text, source, LONGEST_SENTENCE)

    def _notes(self, notes: Iterable[str], source: LookUp) -> list[str]:
        return [f"- Note: {self.sentence(note, source)}" for note in notes]

    def _value(
        self,
        text: str,
        label: str,
        source: LookUp,
        provenance: Provenance | None,
        about: Names = (),
    ) -> str:
        if provenance is None:
            raise ValueError(f"{label} has no origin")
        limits = [
            tuple(dict.fromkeys(_name(text) for text in names if text))
            for names in source.only.values()
        ]
        label = ", ".join([label, *(f"only {names[0]}" for names in limits)])
        fact = Fact(
            text,
            source,
            label,
            provenance,
            (*about, *limits),
        )
        return self._new(fact, text)

    # --- Figures ---

    def _figure(self, item: Evidence, source: LookUp) -> str:
        figure, name = item.figure, item.label
        origin, currency = figure.provenance, figure.currency or self.currency
        about = tuple((_name(text),) for text in item.about)
        label = self._plain(name, source)
        if figure.value is None:
            return f"{label}: not available. {self.sentence(figure.reason or '', source)}"
        parts = [
            self._value(
                amounts.written(figure.value, figure.unit, currency), name, source, origin, about
            )
        ]
        if figure.coverage is not None:
            share = amounts.written(figure.coverage, "ratio", currency)
            title = f"{name}, share of {figure.coverage_of} that it covers"
            covers = self._value(share, title, source, origin, about)
            parts.append(f"covers this share of the {figure.coverage_of}: {covers}")
        # For a full year both comparisons are about the same days.
        by_days = {item.period.start: item for item in figure.comparisons}
        for earlier in by_days.values():
            parts += self._comparison(earlier, item, source, currency)
        return f"{label}: {' | '.join(parts)}"

    def _comparison(
        self, item: Comparison, of: Evidence, source: LookUp, currency: str
    ) -> Iterable[str]:
        basis, figure = BASIS[item.basis], of.figure
        names = tuple((_name(text),) for text in of.about)
        if item.value is None:
            yield f"no value {basis}: {self.sentence(item.reason or '', source)}"
            return
        dates = amounts.between(item.period.start, item.period.end)
        about = (*names, (dates, *EARLIER))
        value = self._value(
            amounts.written(item.value, figure.unit, currency),
            f"{of.label}, {basis}",
            source,
            figure.provenance,
            about,
        )
        yield f"{basis} ({self.words(dates, source)}): {value}"
        if item.change is None:
            yield f"no growth rate: {self.sentence(item.reason or '', source)}"
            return
        than = " than ".join([change(item.change, item.change_unit, currency), basis])
        yield self._value(
            f"the same as {basis}" if item.change == 0 else than,
            f"{of.label}, change",
            source,
            figure.provenance,
            names,
        )

    # --- Tables ---

    def _table(self, table: Table, source: LookUp, most: int) -> Iterable[str]:
        yield f"\n## {self._plain(table.title, source)}"
        if table.reason:
            yield f"- No rows: {self.sentence(table.reason, source)}"
        elif table.people:
            yield "Each row is about one customer, so the rows are not given to you."
        if table.rows and not table.people:
            shown = table.rows[:most]
            yield self._size(table, len(shown), source)
            yield "Columns: " + " | ".join(
                self._plain(column.title, source) for column in table.columns
            )
            for row in shown:
                yield "- " + " | ".join(self._row(table, row, source))
        yield from self._notes(table.notes, source)

    def _size(self, table: Table, shown: int, source: LookUp) -> str:
        search = _name(source.search)
        title = f"{table.title} with “{search}” in the name" if search else table.title

        def count(number: int, label: str) -> str:
            text = amounts.written(number, "count", self.currency)
            about = ((search,),) if search else ()
            return self._value(text, f"{title}, {label}", source, table.origin, about)

        total = count(max(table.total, shown), "how many")
        if table.total <= shown:
            return f"Rows: {total}"
        return f"Rows: the first {count(shown, 'how many are shown')} of {total}"

    def _row(self, table: Table, row: tuple[Cell, ...], source: LookUp) -> Iterable[str]:
        names, about = _names(row[: table.names])
        for column, cell in zip(table.columns, row, strict=True):
            if cell is None:
                yield "not available"
            elif isinstance(cell, str):
                yield self._quoted(cell, source)
            elif isinstance(cell, date):
                yield self.words(amounts.day(cell), source)
            else:
                text = self._cell(cell, column)
                yield self._value(text, f"{column.title}, {names}", source, table.origin, about)

    def _cell(self, value: Decimal | int, column: Column) -> str:
        if column.kind == "change":
            return change(Decimal(value), "ratio", self.currency)
        return amounts.written(value, column.kind, self.currency)


def change(value: Decimal, unit: Literal["ratio", "points"], currency: str) -> str:
    """The direction is part of the text, so that it cannot get lost."""
    size = amounts.written(abs(value), "ratio", currency)
    if value == 0:
        return "the same"
    if unit == "points":
        return f"{size.replace('%', ' points')} {'higher' if value > 0 else 'lower'}"
    return f"{size} {'more' if value > 0 else 'less'}"


def _names(cells: tuple[Cell, ...]) -> tuple[str, Names]:
    """What a row is called, and what an answer about it has to mention."""
    texts = [_name(cell) for cell in cells if isinstance(cell, str)]
    days = [cell for cell in cells if isinstance(cell, date)]
    if not days:
        return ", ".join(texts), tuple((text,) for text in texts)
    dates = amounts.between(days[0], days[-1])
    return ", ".join([*texts, dates]), ((*texts, *map(amounts.day, days)),)
