"""Says what a file seems to be. The person confirms it or chooses otherwise."""

import itertools
from dataclasses import dataclass, field, replace

from app.imports.datasets import DATASETS, Cells, Dataset, Suggestion, suggest
from app.imports.names import about_purchases, same_name, words
from app.imports.reader import Book, FileProblem, Row, Table
from app.imports.values import is_total

LOOK_AT_ROWS = 1_000
LOOK_AT_SHEETS = 12
# How much better the best type must fit than the next one.
CLEARLY = 2

# Headings that say nothing about the kind of file.
_COMMON = (
    *("id", "name", "date", "type", "title", "description", "text", "comment", "content"),
    *("cost", "amount", "revenue", "orders", "results", "created at", "product", "feedback"),
    *("views", "score", "tier", "end", "start", "cancelled"),
)


@dataclass(frozen=True)
class Guess:
    dataset: str
    suggestion: Suggestion
    # Labels of the columns that this type needs and the file does not show.
    missing: list[str]
    # Whether a column is there that other kinds of file do not have.
    telling: bool
    # Whether everything needed is there, or can be typed for the whole file.
    fits: bool
    score: int


@dataclass
class Look:
    table: Table
    rows: list[Row]
    guesses: list[Guess] = field(default_factory=list)
    # The type, when only one fits.
    dataset: str | None = None
    mapping: dict[str, str] = field(default_factory=dict)
    unclear: dict[str, list[str]] = field(default_factory=dict)


def _guess(dataset: Dataset, headers: list[str], rows: Cells) -> Guess:
    suggestion = suggest(dataset, headers, rows)
    found = {*suggestion.mapping, *suggestion.unclear}
    lacking = [item for item in dataset.fields if item.required and item.key not in found]
    missing = [item.label for item in lacking]
    groups = [group for group in dataset.one_of if found.isdisjoint(group)]
    missing += [" or ".join(dataset.field(key).label for key in group) for group in groups]
    names = {
        key: [suggestion.mapping[key]] if key in suggestion.mapping else suggestion.unclear[key]
        for key in found
    }
    telling = suggestion.known or any(
        not any(same_name(header, common) for common in _COMMON)
        for key in dataset.telling
        for header in names.get(key, [])
    )
    needed = {item.key for item in dataset.fields if item.required}
    needed |= {key for group in dataset.one_of for key in group}
    # A quantity can also be how many items the whole order has.
    if dataset.by_order and found.isdisjoint(("line_number", "product")):
        whole = _guess(dataset.by_order, headers, rows)
        if not whole.missing:
            return replace(whole, fits=whole.fits and _lists_orders(whole, headers))
    single = dataset.by_sale if "order_id" not in found else None
    if single and _lists_sales(single, names, headers):
        groups, lacking, missing, telling = [], [], [], True
    return Guess(
        dataset=dataset.key,
        suggestion=suggestion,
        missing=missing,
        telling=telling,
        fits=telling and not groups and all(item.one_value for item in lacking),
        score=sum(2 if key in needed else 1 for key in found),
    )


_SELLING = {"sale", "sales", "sold", "selling"}


def _lists_sales(single: Dataset, names: dict[str, list[str]], headers: list[str]) -> bool:
    """A file without order numbers has everything that single sales need. Goods that
    were bought or moved look the same, so a heading must speak of selling."""
    return (
        all(item.key in names for item in single.fields if item.required)
        and not any(names.keys().isdisjoint(group) for group in single.one_of)
        and any(_SELLING & set(words(header)) for found in names.values() for header in found)
        and not any(about_purchases(header) for header in headers)
    )


def _lists_orders(guess: Guess, headers: list[str]) -> bool:
    """A number, a date and an amount are also in a bank statement and in a list of
    bills to pay. Those are only sales if the person says so."""
    number = guess.suggestion.mapping.get("order_id")
    vague = DATASETS[guess.dataset].field("order_id").or_else
    return not any(number and same_name(number, name) for name in vague) and not any(
        about_purchases(header) for header in headers
    )


def recognise(headers: list[str], rows: Cells) -> list[Guess]:
    """All types, the best first."""
    guesses = [_guess(dataset, headers, rows) for dataset in DATASETS.values()]
    return sorted(guesses, key=lambda guess: (guess.fits, guess.score), reverse=True)


def clear_winner(guesses: list[Guess]) -> Guess | None:
    best = next((guess for guess in guesses if guess.fits), None)
    if best is None:
        return None
    for other in guesses:
        if other is best or not other.telling:
            continue
        # One that lacks a column can still be what the file is.
        if other.score > best.score or (other.fits and best.score - other.score < CLEARLY):
            return None
    return best


def _look_at(table: Table, kind: str | None) -> Look:
    rows = list(itertools.islice(table.rows, LOOK_AT_ROWS))
    cells = [cells for _, cells in rows if not is_total(cells)]
    look = Look(table, rows, recognise(table.headers, cells))
    best = clear_winner(look.guesses)
    look.dataset = kind or (best.dataset if best else None)
    if look.dataset:
        chosen = next(guess for guess in look.guesses if guess.dataset == look.dataset)
        look.mapping = chosen.suggestion.mapping
        look.unclear = chosen.suggestion.unclear
    return look


def look(
    book: Book, kind: str | None = None, sheet: str | None = None, heading_row: int | None = None
) -> Look:
    """Reads the start of the file. Without a sheet it takes the one that fits best,
    because many workbooks start with a cover page."""
    if sheet or heading_row or len(book.sheets) < 2:
        return _look_at(book.table(sheet, heading_row), kind)
    looks: list[Look] = []
    problem: FileProblem | None = None
    for name in book.sheets[:LOOK_AT_SHEETS]:
        try:
            looks.append(_look_at(book.table(name), kind))
        except FileProblem as found:
            problem = problem or found
    if not looks:
        raise problem

    def quality(item: Look) -> tuple[bool, int]:
        best = item.guesses[0]
        if kind:
            best = next(guess for guess in item.guesses if guess.dataset == kind)
        return best.fits, best.score if best.fits else 0

    return max(looks, key=quality)
