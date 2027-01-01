"""Says what a file seems to be. The person confirms it or chooses otherwise."""

import itertools
from dataclasses import dataclass, field, replace

from app.imports.columns import Columns, is_called
from app.imports.datasets import DATASETS, SALES, Dataset, Suggestion, could_be, suggest
from app.imports.names import about_purchases, names_a_vendor, words
from app.imports.parsing import is_blank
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


def _guess(dataset: Dataset, columns: Columns) -> Guess:
    suggestion = suggest(dataset, columns)
    found = {*suggestion.mapping, *suggestion.unclear}
    lacking = [item for item in dataset.fields if item.required and item.key not in found]
    groups = [group for group in dataset.one_of if found.isdisjoint(group)]
    names = {
        key: [suggestion.mapping[key]] if key in suggestion.mapping else suggestion.unclear[key]
        for key in found
    }
    telling = suggestion.known or any(
        not is_called(header, _COMMON) for key in dataset.telling for header in names.get(key, [])
    )
    if dataset is DATASETS["reviews"]:
        telling = telling or "review" in columns.words
    needed = {item.key for item in dataset.fields if item.required}
    needed |= {key for group in dataset.one_of for key in group}
    if dataset is SALES and not suggestion.known:
        # A quantity can also be how many items the whole order has. A price of one
        # unit is only in a register that has one row for each voucher.
        if (
            (lacking or groups)
            and found.isdisjoint(("line_number", "product"))
            and ("unit_price" not in found or _is_a_register(suggestion, columns))
        ):
            whole = _guess(dataset.by_order, columns)
            if not whole.missing:
                return replace(whole, fits=whole.fits and _lists_orders(whole, columns))
        bought = _bought(columns)
        sold = _speaks_of_selling(names) and not bought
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
        telling = telling and not bought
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


def _speaks_of_selling(names: dict[str, list[str]]) -> bool:
    """Goods that were bought or moved have the same columns as goods that were sold,
    so a heading must say that somebody sold them, or to whom."""
    used = {word for found in names.values() for header in found for word in words(header)}
    return not used.isdisjoint(_SELLING | _WHO_BUYS_OR_SELLS)


def _bought(columns: Columns) -> bool:
    """A bill of a supplier looks like one for a customer. A vendor can also be the
    brand of what was sold, and then another heading says that it was sold."""
    if any(map(about_purchases, columns.headers)):
        return True
    return columns.words.isdisjoint(_SELLING | _WHO_BUYS_OR_SELLS) and any(
        map(names_a_vendor, columns.headers)
    )


def _is_a_register(suggestion: Suggestion, columns: Columns) -> bool:
    number = suggestion.mapping.get("order_id")
    if number is None or "voucher" not in words(number):
        return False
    found = [str(cell).strip() for cell in columns.cells(number) if not is_blank(cell)]
    return len(set(found)) == len(found)


def _names_goods(names: dict[str, list[str]]) -> bool:
    return any(not _GOODS.isdisjoint(words(header)) for header in names.get("product", []))


def _names_an_order(sales: Guess) -> bool:
    """Whether a column is surely the number of an order or an invoice."""
    number = sales.suggestion.mapping.get("order_id")
    return number is not None and not is_called(number, SALES.field("order_id").or_else)


def _lists_orders(guess: Guess, columns: Columns) -> bool:
    """A number, a date and an amount are also in a bank statement and in a list of
    bills to pay. Those are only sales if the person says so."""
    return _names_an_order(guess) and not _bought(columns)


def _no_list_of(sales: Guess, others: dict[str, Guess]) -> set[str]:
    """Types whose columns are all there although a row is something else. What people
    bought also says who they are and what it was."""
    found = sales.suggestion.mapping
    seen = {*found, *sales.suggestion.unclear}
    day = "order_date" in found and "created" not in words(found["order_date"])
    no: set[str] = set()
    if (
        _names_an_order(sales)
        or "quantity" in seen
        or ("amount" in seen and not seen.isdisjoint(("product", "category", "order_date")))
    ):
        no.add("customers")
    if _names_an_order(sales) or ("quantity" in seen and day):
        no.add("products")
    review = others["reviews"].suggestion.mapping
    if {"body", "rating"} <= review.keys():
        name = others["products"].suggestion.mapping.get("name")
        if name and words(name) == ("title",):
            no.add("products")  # it is the title of the review
    return no


def recognise(columns: Columns) -> list[Guess]:
    """All types, the best first."""
    guesses = {key: _guess(dataset, columns) for key, dataset in DATASETS.items()}
    for key in _no_list_of(guesses[SALES.key], guesses):
        guesses[key] = replace(guesses[key], fits=False, telling=False)
    return sorted(guesses.values(), key=lambda guess: (guess.fits, guess.score), reverse=True)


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
    columns = Columns(table.headers, cells)
    look = Look(table, rows, recognise(columns))
    best = clear_winner(look.guesses)
    look.dataset = kind or (best.dataset if best else None)
    if look.dataset:
        chosen = next(guess for guess in look.guesses if guess.dataset == look.dataset)
        look.mapping = chosen.suggestion.mapping
        look.unclear = chosen.suggestion.unclear | could_be(
            DATASETS[look.dataset], columns, chosen.suggestion
        )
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
