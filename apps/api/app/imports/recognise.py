"""Says what a file seems to be. The person confirms it or chooses otherwise."""

import itertools
from dataclasses import dataclass, field, replace

from app.imports.datasets import DATASETS, SALES, Cells, Dataset, Suggestion, suggest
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
    *("views", "score", "tier", "end", "start", "cancelled", "number"),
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
    groups = [group for group in dataset.one_of if found.isdisjoint(group)]
    names = {
        key: [suggestion.mapping[key]] if key in suggestion.mapping else suggestion.unclear[key]
        for key in found
    }
    telling = suggestion.known or any(
        not any(same_name(header, common) for common in _COMMON)
        for key in dataset.telling
        for header in names.get(key, [])
    )
    if dataset is DATASETS["reviews"]:
        telling = telling or any("review" in words(header) for header in headers)
    needed = {item.key for item in dataset.fields if item.required}
    needed |= {key for group in dataset.one_of for key in group}
    if dataset is SALES and not suggestion.known:
        # A quantity can also be how many items the whole order has. A price of one
        # unit cannot be that of an order.
        if (lacking or groups) and found.isdisjoint(("line_number", "product", "unit_price")):
            whole = _guess(dataset.by_order, headers, rows)
            if not whole.missing:
                return replace(whole, fits=whole.fits and _lists_orders(whole, headers))
        sold = _speaks_of_selling(names, headers)
        if "order_id" not in found and sold:
            single = dataset.by_sale
            left = [item for item in single.fields if item.required and item.key not in found]
            open_groups = [group for group in single.one_of if found.isdisjoint(group)]
            if not open_groups and all(item.one_value for item in left):
                lacking, groups, telling = left, [], True
        telling = telling or (sold and "order_id" in found)
        # How many is only left to the person where a row clearly is a thing that was sold.
        if any(item.key == "quantity" for item in lacking) and not _names_goods(names):
            telling = False
    return Guess(
        dataset=dataset.key,
        suggestion=suggestion,
        missing=[item.label for item in lacking]
        + [" or ".join(dataset.field(key).label for key in group) for group in groups],
        telling=telling,
        fits=telling and not groups and all(item.one_value for item in lacking),
        score=sum(2 if key in needed else 1 for key in found),
    )


_SELLING = {"sale", "sales", "sold", "selling"}
_WHO_BUYS_OR_SELLS = {"customer", "client", "buyer", "salesperson", "seller", "rep", "cashier"}
_GOODS = {"product", "item", "sku", "article", "service", "stock", "asin"}


def _speaks_of_selling(names: dict[str, list[str]], headers: list[str]) -> bool:
    """Goods that were bought or moved have the same columns as goods that were sold,
    so a heading must say that somebody sold them, or to whom."""
    used = {word for found in names.values() for header in found for word in words(header)}
    return not used.isdisjoint(_SELLING | _WHO_BUYS_OR_SELLS) and not any(
        about_purchases(header) for header in headers
    )


def _names_goods(names: dict[str, list[str]]) -> bool:
    return any(not _GOODS.isdisjoint(words(header)) for header in names.get("product", []))


def _lists_orders(guess: Guess, headers: list[str]) -> bool:
    """A number, a date and an amount are also in a bank statement and in a list of
    bills to pay. Those are only sales if the person says so."""
    number = guess.suggestion.mapping.get("order_id")
    vague = DATASETS[guess.dataset].field("order_id").or_else
    return (
        number is not None
        and not any(same_name(number, name) for name in vague)
        and not any(about_purchases(header) for header in headers)
    )


def recognise(headers: list[str], rows: Cells) -> list[Guess]:
    """All types, the best first."""
    guesses = [_guess(dataset, headers, rows) for dataset in DATASETS.values()]
    sales = next(guess for guess in guesses if guess.dataset == SALES.key)
    seen = {*sales.suggestion.mapping, *sales.suggestion.unclear}
    if "amount" in seen and not seen.isdisjoint(("product", "category")):
        # What people bought, so a row is not a person, whatever else it says of them.
        guesses = [
            replace(guess, fits=False) if guess.dataset == "customers" else guess
            for guess in guesses
        ]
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
