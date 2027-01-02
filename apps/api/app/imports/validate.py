"""Checks every row of a file and builds the records to store.

A row is either fully understood or rejected with a reason. Rows are never
repaired, and a rejected row is reported wherever it would have counted.
"""

import hashlib
import json
from collections import defaultdict, deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Context, Decimal, localcontext
from typing import Any
from zoneinfo import ZoneInfo

from app.core.models import (
    Customer,
    CustomerOrder,
    MarketingSpend,
    OrderLine,
    Product,
    Review,
    Subscription,
    Versioned,
)
from app.core.numbers import plain
from app.imports import letters, parsing, together
from app.imports.datasets import SALES, WITHOUT_NUMBER, Dataset, Field
from app.imports.doubts import NO_STATUS, Answers, discount_as_read, find_doubts, share_of
from app.imports.parsing import Cell, CellError, Share
from app.imports.reader import FileProblem, Table
from app.imports.values import is_total, typed_value

Values = dict[str, Any]
Records = dict[type[Versioned], list[Values]]

# Two numbers of 15 digits before and 20 after the point multiply without rounding.
EXACT = Context(prec=100)

TOTAL_ROW = "This row adds up others, so it is not an entry of its own"
HEADING_ROW = "This row repeats the headings"
NEGATIVE = "This cannot be negative"


@dataclass(frozen=True)
class RowError:
    row_number: int
    column: str | None
    value: str | None
    reason: str


@dataclass(frozen=True)
class Options:
    mapping: dict[str, str]
    currency: str
    timezone: ZoneInfo
    today: date
    date_format: str | None = None
    decimal_mark: str | None = None
    max_rows: int = 200_000
    answers: Answers = field(default_factory=Answers)
    # Typed for every row, by field.
    fixed: dict[str, str] = field(default_factory=dict)


@dataclass
class Checked:
    questions: list[dict[str, Any]] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    rows: list[tuple[int, Values]] = field(default_factory=list)
    records: Records = field(default_factory=dict)
    row_count: int = 0
    # The columns of the file that hold something.
    columns: list[str] = field(default_factory=list)
    # What could be wrong although every row is fine.
    notes: list[str] = field(default_factory=list)

    @property
    def rejected_count(self) -> int:
        return len({error.row_number for error in self.errors})


# The word "total" in one of these means a sum. A product may well be called Total.
_NAMES_AN_ENTRY = {
    *("order_id", "line_number", "product", "product_id", "customer_id", "subscription_id"),
    "channel",
}


@dataclass(frozen=True)
class _How:
    """How the cells of this file are read."""

    date_format: str
    decimal_mark: str
    # ID columns in which every cell ends with .0.
    whole: set[str]
    mixed_units: tuple[str, str] | None
    # Whether a price below zero can belong to a return.
    sales: bool


def check(dataset: Dataset, table: Table, options: Options) -> Checked:
    rows: deque[tuple[int, list[Cell]]] = deque()
    for item in table.rows:
        if len(rows) >= options.max_rows:
            raise FileProblem(f"This file has more than {options.max_rows:,} rows. Split it up.")
        rows.append(item)
    if not rows:
        raise FileProblem("This file has a heading row but no data.")

    layout = dataset.read_as(options.answers.row_is)
    position = {key: table.headers.index(header) for key, header in options.mapping.items()}
    mapped = [item for item in layout.fields if item.key in position]
    result = Checked(row_count=len(rows), columns=_in_use(table.headers, rows))
    if dataset is SALES:
        question = together.settle_blanks(rows, table.headers, position, options.answers.blank_is)
        if question:
            result.questions.append(question)

    date_format = options.date_format
    if date_format is None:
        date_format, question = parsing.settle_date_format(
            _cells(rows, position, mapped, {"date"}), options.today
        )
        if question:
            result.questions.append(question)
    decimal_mark = options.decimal_mark
    if decimal_mark is None:
        decimal_mark, question = parsing.settle_decimal_mark(
            _cells(rows, position, mapped, {"money", "quantity", "count", "rating"}),
            None if "currency" in position else options.currency,
        )
        if question:
            result.questions.append(question)
    if result.questions:
        return result

    def column(key: str) -> Iterable[Cell]:
        return (cells[position[key]] for _, cells in rows) if key in position else ()

    how = _How(
        date_format,
        decimal_mark,
        whole={
            item.key
            for item in mapped
            if item.kind == "ref" and together.turned_into_numbers(column(item.key))
        },
        mixed_units=parsing.mixed_units(column("quantity")),
        sales=dataset is SALES,
    )
    said = {}
    if dataset is SALES:
        said = together.says_no_sale(rows, table.headers, options.mapping.values())

    read_as = "in the currency of their row" if "currency" in position else f"as {options.currency}"
    lost = letters.say_mended(table.garbled) if table.garbled else []
    for item in mapped:
        lost += letters.lost(item.kind, options.mapping[item.key], column(item.key), read_as)

    needed = {item.key for item in mapped if item.required}
    # Of each group, the first mapped field is needed too. A sales line that does
    # not count can lack its amount, so that is checked later.
    needed |= {
        next(key for key in group if key in position)
        for group in layout.one_of
        if "amount" not in group
    }

    currencies = _currencies(dataset, rows, position)
    # A currency decides how the amounts beside it are read, so it comes first.
    mapped.sort(key=lambda item: item.kind != "currency")
    typed = {
        item.key: typed_value(item.kind, options.fixed[item.key])
        for item in dataset.fields
        if item.key in options.fixed
    }
    everything: list[tuple[int, Values]] = []
    failed: set[int] = set()
    totals: set[int] = set()
    while rows:  # each row is let go once it is read, because large files fill the memory
        number, cells = rows.popleft()
        values: Values = {item.key: typed.get(item.key) for item in dataset.fields}
        before = len(result.errors)
        values["currency"] = currencies.get(number, options.currency)
        for item in mapped:
            cell = cells[position[item.key]]
            try:
                value = _convert(item, cell, values["currency"], how, options)
                if value is None and item.key in needed:
                    raise CellError("This is empty")
                if value is not None:
                    values[item.key] = value
            except CellError as problem:
                failed.add(number)
                result.errors.append(
                    RowError(number, options.mapping[item.key], _shown(cell), str(problem))
                )
        # The sum at the end of a report must not become an order or a customer.
        if is_total(cells[position[key]] for key in needed & _NAMES_AN_ENTRY) or (
            number in failed and is_total(cells)
        ):
            failed.add(number)
            totals.add(number)
            result.errors[before:] = [RowError(number, None, None, TOTAL_ROW)]
        elif together.repeats_headings(cells, table.headers):
            failed.add(number)
            totals.add(number)
            result.errors[before:] = [RowError(number, None, None, HEADING_ROW)]
        everything.append((number, values))
    if dataset is SALES:
        real = [row for row in everything if row[0] not in totals]
        failed |= _settle_signs(real, result, options)
        entries = [values for _, values in real]
        if options.answers.row_is == "sale":
            _name_sales(entries)
        _settle_status(entries)
        result.questions = find_doubts(entries, options.mapping, options.answers)
        if result.questions:
            result.errors = []
            return result
    result.rows = [row for row in everything if row[0] not in failed]

    with localcontext(EXACT):
        _BUILDERS[dataset.key](result, options)
    bad = {error.row_number for error in result.errors}
    result.rows = [row for row in result.rows if row[0] not in bad]
    result.errors.sort(key=lambda error: error.row_number)
    if said:
        counted = {
            number
            for number, values in result.rows
            if values["counts"] and (values["amount"] or 0) > 0
        }
        result.notes = together.name_no_sales(said, counted)
    result.notes += lost
    return result


def _cells(
    rows: Iterable, position: dict[str, int], mapped: list[Field], kinds: set[str]
) -> Iterable:
    columns = [position[item.key] for item in mapped if item.kind in kinds]
    return (cells[column] for _, cells in rows for column in columns)


def _in_use(headers: list[str], rows: Iterable) -> list[str]:
    """Exports have many columns that are always empty, or zero in every row. A
    warning about those would help nobody."""
    empty = list(range(len(headers)))
    for _, cells in rows:
        empty = [
            place for place in empty if cells[place] is None or not str(cells[place]).strip(" 0.,-")
        ]
        if not empty:
            break
    return [name for place, name in enumerate(headers) if place not in empty]


def _currencies(dataset: Dataset, rows: Iterable, position: dict[str, int]) -> dict[int, str]:
    """The currency of each row that lacks its own. In many files only the first
    row of an order has one, and it counts for the whole order."""
    if dataset is not SALES or not {"currency", "order_id"} <= position.keys():
        return {}
    first: dict[str, str] = {}
    lacking: list[tuple[int, str]] = []
    for number, cells in rows:
        try:
            order = parsing.as_ref(cells[position["order_id"]])
            code = parsing.as_currency(cells[position["currency"]])
        except CellError:
            continue  # the row is refused later, with the reason
        if order and code:
            first.setdefault(order, code)
        elif order:
            lacking.append((number, order))
    return {number: first[order] for number, order in lacking if order in first}


# What tells one sale from another. A status is left out, because it changes from
# one export to the next, and so are costs and discounts, which people correct.
_FACTS_OF_A_SALE = (
    *("order_date", "customer_id", "product", "quantity", "amount", "currency"),
    *("region", "channel", "campaign"),
)


def _name_sales(rows: list[Values]) -> None:
    """Gives each sale without an order number a name made from what the file says
    about it, so that the same sale is found again in the next file. Equal sales
    are counted, which keeps all of them."""
    copies: dict[str, int] = defaultdict(int)
    for values in rows:
        facts = [values[key] for key in _FACTS_OF_A_SALE]
        if values["product"] is None:
            facts.append(values["category"])
        if values["amount"] is None:
            facts.append(values["unit_price"])
        base = _key(*(plain(fact) if isinstance(fact, Decimal) else fact for fact in facts))
        copies[base] += 1
        name = hashlib.sha256(_key(base, copies[base]).encode()).hexdigest()[:16]
        values["order_id"] = WITHOUT_NUMBER + name


def _settle_signs(rows: list[tuple[int, Values]], result: Checked, options: Options) -> set[int]:
    """Some systems put a minus sign before every number of a return, and some before
    every discount. Returns the rows in which such a sign makes no sense."""
    refused: set[int] = set()

    def refuse(number: int, values: Values, key: str) -> None:
        refused.add(number)
        shown = _written(values[key])
        result.errors.append(RowError(number, options.mapping[key], shown, NEGATIVE))
        values[key] = None

    sold = []
    for number, values in rows:
        returned = (values["quantity"] or 0) < 0 or (values["amount"] or 0) < 0
        for key in ("unit_price", "unit_cost"):
            if (values[key] or 0) >= 0:
                continue
            if returned:
                values[key] = abs(values[key])
            else:
                refuse(number, values, key)
        if values["discount"] is not None and returned:
            values["discount"] = _without_sign(values["discount"])
        elif values["discount"] is not None:
            sold.append((number, values))
    below = [row for row in sold if _size(row[1]["discount"]) < 0]
    both = any(_size(values["discount"]) > 0 for _, values in sold)
    for number, values in below:
        if both:
            refuse(number, values, "discount")
        else:
            values["discount"] = _without_sign(values["discount"])
    return refused


def _size(discount: Decimal | Share) -> Decimal:
    return discount.part if isinstance(discount, Share) else discount


def _without_sign(discount: Decimal | Share) -> Decimal | Share:
    return Share(abs(discount.part)) if isinstance(discount, Share) else abs(discount)


def _settle_status(rows: list[Values]) -> None:
    """A line without a status has the first one of its order, and a cancellation
    date counts for all lines. Refused rows can still say either."""
    status: dict[str, str] = {}
    cancelled: dict[str, date] = {}
    for values in rows:
        if values["status"]:
            status.setdefault(values["order_id"], values["status"])
        if values["cancelled_on"]:
            cancelled.setdefault(values["order_id"], values["cancelled_on"])
    for values in rows:
        values["status"] = values["status"] or status.get(values["order_id"])
        values["cancelled_on"] = cancelled.get(values["order_id"])


def _shown(cell: Cell) -> str | None:
    return None if cell is None else str(cell)[:200]


def _written(value: Decimal | Share | None) -> str | None:
    return f"{value.part * 100:f}%" if isinstance(value, Share) else _shown(value)


def _convert(item: Field, cell: Cell, currency: str, how: _How, options: Options) -> Any:
    match item.kind:
        case "ref":
            if item.key in how.whole and isinstance(cell, str):
                cell = cell.strip().removesuffix(".0")
            return parsing.as_ref(cell)
        case "text":
            return parsing.as_text(cell, item.limit)
        case "body":
            return parsing.as_body(cell)
        case "date":
            found = parsing.parse_date(cell, how.date_format, options.timezone, options.today)
            if found and not item.allow_future and found > parsing.latest_allowed(options.today):
                raise CellError("This date is in the future")
            return found
        case "currency":
            return parsing.as_currency(cell)
    whose = parsing.ROW_IS if "currency" in options.mapping else parsing.UPLOAD_IS
    mark = how.decimal_mark
    if item.key == "discount":
        number = parsing.parse_discount(cell, mark, currency, whose)
    elif item.kind == "quantity":
        if how.mixed_units and parsing.unit_of(cell):
            one, other = how.mixed_units
            raise CellError(
                f"This column has both {one} and {other}. Give all quantities in one of them"
            )
        number = parsing.parse_quantity(cell, mark, currency, whose)
    else:
        number = parsing.parse_number(cell, mark, currency, whose)
    if number is None:
        return None
    never_below_zero = item.kind in ("count", "rating") or item.key in _NEVER_BELOW_ZERO
    if never_below_zero and _size(number) < 0 and not how.sales:
        raise CellError(NEGATIVE)
    return number


# In a sale it depends on the rest of the row. See _settle_signs.
_NEVER_BELOW_ZERO = {"unit_cost", "price", "spend"}


# --- Building records ---------------------------------------------------------


def _key(*parts: Any) -> str:
    """Joined as JSON, so the parts ("a", "b,c") and ("a,b", "c") stay different."""
    return json.dumps([None if part is None else str(part) for part in parts], ensure_ascii=False)


def _reject_repeats(
    result: Checked, key_of: Callable[[Values], Any], describe: Callable[[Values], str]
) -> None:
    """Rejects every copy. Keeping one would mean guessing which one is right."""
    seen: dict[Any, list[tuple[int, Values]]] = defaultdict(list)
    for row in result.rows:
        seen[key_of(row[1])].append(row)
    for copies in seen.values():
        if len(copies) < 2:
            continue
        numbers = [number for number, _ in copies]
        listed = ", ".join(str(number) for number in numbers[:4])
        if len(numbers) > 4:
            listed += f" and {len(numbers) - 4} more"
        for number, values in copies:
            result.errors.append(
                RowError(number, None, None, f"{describe(values)} (rows {listed})")
            )


def _good_rows(result: Checked) -> Iterable[tuple[int, Values]]:
    bad = {error.row_number for error in result.errors}
    return (row for row in result.rows if row[0] not in bad)


def _simple(
    result: Checked,
    model: type[Versioned],
    key: Callable[[Values], str],
    record: Callable[[Values], Values],
) -> None:
    result.records[model] = [
        {"row_number": number, "natural_key": key(values), **record(values)}
        for number, values in _good_rows(result)
    ]


def line_key(values: Values) -> str:
    if values["line_number"] is not None:
        return _key(values["order_id"], "line", values["line_number"])
    if values["quantity"] is None:
        return _key(values["order_id"], "whole")
    if values["product"] is None:
        return _key(values["order_id"], "category", values["category"])
    return _key(values["order_id"], "product", values["product"])


def _repeated(values: Values) -> str:
    order = f"Order {values['order_id']}"
    if values["line_number"] is not None:
        return f"{order} has line {values['line_number']} more than once"
    if values["quantity"] is None:
        return f"{order} is in more than one row, so a row is not a whole order here"
    return (
        f"{order} lists {values['product'] or values['category']} more than once. "
        "Add a line number column, or combine the rows"
    )


_ORDER_FACTS = {
    "order_date": "date",
    "customer_id": "customer",
    "region": "region",
    "channel": "channel",
    "campaign": "campaign",
    "currency": "currency",
}


# Also about the order. A file often gives them on its first row only, and two
# people can share an order, so lines may differ.
_SHARED_FACTS = ("salesperson", "payment_method", "customer_type")


class _Refused(ValueError):
    def __init__(self, key: str, reason: str) -> None:
        super().__init__(reason)
        self.key = key


def _check_signs(quantity: Decimal, amount: Decimal) -> None:
    if quantity < 0 < amount:
        raise _Refused(
            "amount", "The quantity is negative but the amount is not. A return needs both negative"
        )
    if amount < 0 < quantity:
        raise _Refused(
            "amount",
            "The amount is negative but the quantity is not. For a return, make the quantity "
            "negative. For a refund with nothing sent back, use quantity 0",
        )


def _settle_amounts(values: Values, options: Options) -> None:
    """Fills in the amount, the discount and the cost as the answers say to read
    them. Each stays None when the file does not give it. A whole order has no
    quantity, and then its amount is given and it has no cost."""
    answers = options.answers
    if "quantity" in options.fixed and (values["amount"] or 0) < 0:
        values["quantity"] = -values["quantity"]  # the row is a return
    quantity: Decimal | None = values["quantity"]
    discount = discount_as_read(values["discount"], answers)
    if isinstance(discount, Share) and discount.part > 1:
        raise _Refused("discount", "A discount cannot be more than 100%")

    if "amount" in options.mapping:
        amount = values["amount"]
        if amount is not None and quantity is not None:
            _check_signs(quantity, amount)
    elif values["unit_price"] is None:
        amount = None
    else:
        amount = quantity * values["unit_price"]
        if discount is not None and answers.price_is == "before":
            full = abs(amount)
            discount = full * discount.part if isinstance(discount, Share) else discount
            if discount > full:
                raise _Refused("discount", "This is more than the price of the line")
            amount = (full - discount).copy_sign(amount)
        if abs(amount) >= parsing.MAX_MAGNITUDE:
            raise _Refused("unit_price", "The amount of this line is too large")
    if amount is None and values["counts"]:
        raise _Refused("amount" if "amount" in options.mapping else "unit_price", "This is empty")

    if isinstance(discount, Share):
        if discount.part == 1:
            raise _Refused(
                "discount",
                "A discount of 100% leaves no amount to work from. Give it as an amount",
            )
        discount = None if amount is None else share_of(amount, discount.part)

    if answers.cost_is == "none":
        values["unit_cost"] = None
    cost = values["unit_cost"]
    values["total_cost"] = None
    if cost is not None and answers.cost_is == "line":
        if cost < 0 <= quantity:
            raise _Refused("unit_cost", NEGATIVE)
        values["unit_cost"] = None
        values["total_cost"] = -abs(cost) if quantity < 0 else cost
    values["amount"], values["discount"] = amount, discount


def _build_sales(result: Checked, options: Options) -> None:
    statuses = options.answers.statuses or {}
    for number, values in result.rows:
        values["counts"] = values["cancelled_on"] is None and statuses.get(
            values["status"] or NO_STATUS, True
        )
        given = dict(values)
        try:
            _settle_amounts(values, options)
        except _Refused as problem:
            column = options.mapping.get(problem.key)
            result.errors.append(
                RowError(number, column, _written(given[problem.key]), str(problem))
            )

    _reject_repeats(result, line_key, _repeated)

    orders: dict[str, list[tuple[int, Values]]] = defaultdict(list)
    for row in _good_rows(result):
        orders[row[1]["order_id"]].append(row)

    order_records, line_records = [], []
    for order_id, rows in orders.items():
        facts: Values = {}
        conflict = None
        for key, label in _ORDER_FACTS.items():
            found = list(dict.fromkeys(v[key] for _, v in rows if v[key] is not None))
            if len(found) > 1:
                conflict = conflict or (
                    options.mapping[key],
                    f"Order {order_id} has more than one {label}: {found[0]} and {found[1]}",
                )
            facts[key] = found[0] if found else None
        if conflict:
            column, reason = conflict
            result.errors.extend(RowError(number, column, None, reason) for number, _ in rows)
            continue
        order_records.append(
            {
                "row_number": rows[0][0],
                "natural_key": _key(order_id),
                "order_ref": order_id,
                "order_date": facts["order_date"],
                "customer_ref": facts["customer_id"],
                "region": facts["region"],
                "channel": facts["channel"],
                "campaign": facts["campaign"],
                "currency": facts["currency"],
                "cancelled_on": rows[0][1]["cancelled_on"],
            }
        )
        for key in _SHARED_FACTS:
            first = next((values[key] for _, values in rows if values[key] is not None), None)
            for _, values in rows:
                values[key] = values[key] or first
        line_records.extend(
            {
                "row_number": number,
                "natural_key": line_key(values),
                "order_ref": order_id,
                "line_number": values["line_number"],
                "product_ref": values["product"],
                "product_name": values["product_name"],
                "category": values["category"],
                "quantity": values["quantity"],
                "amount": values["amount"],
                "unit_cost": values["unit_cost"],
                "total_cost": values["total_cost"],
                "discount": values["discount"],
                **{key: values[key] for key in _SHARED_FACTS},
                "status": values["status"],
                "counts": values["counts"],
            }
            for number, values in rows
        )
    result.records[CustomerOrder] = order_records
    result.records[OrderLine] = line_records


def _build_customers(result: Checked, options: Options) -> None:
    _reject_repeats(
        result,
        lambda values: values["customer_id"],
        lambda values: f"Customer {values['customer_id']} appears more than once",
    )
    _simple(
        result,
        Customer,
        lambda values: _key(values["customer_id"]),
        lambda values: {
            "customer_ref": values["customer_id"],
            "signup_date": values["signup_date"],
            "region": values["region"],
            "segment": values["segment"],
        },
    )


def _build_products(result: Checked, options: Options) -> None:
    _reject_repeats(
        result,
        lambda values: values["product_id"],
        lambda values: f"Product {values['product_id']} appears more than once",
    )
    _simple(
        result,
        Product,
        lambda values: _key(values["product_id"]),
        lambda values: {
            "product_ref": values["product_id"],
            "name": values["name"],
            "category": values["category"],
            "unit_cost": values["unit_cost"],
            "currency": values["currency"],
        },
    )


def _build_subscriptions(result: Checked, options: Options) -> None:
    for number, values in result.rows:
        if values["end_date"] and values["end_date"] < values["start_date"]:
            result.errors.append(
                RowError(
                    number,
                    options.mapping["end_date"],
                    str(values["end_date"]),
                    "This ends before it starts",
                )
            )

    def key(values: Values) -> str:
        return _key(values["customer_id"], values["start_date"], values["plan"])

    _reject_repeats(
        result,
        key,
        lambda values: f"Customer {values['customer_id']} has this start date and plan twice",
    )
    _simple(
        result,
        Subscription,
        key,
        lambda values: {
            "customer_ref": values["customer_id"],
            "start_date": values["start_date"],
            "end_date": values["end_date"],
            "plan": values["plan"],
            "price": values["price"],
            "currency": values["currency"],
        },
    )


def _build_marketing(result: Checked, options: Options) -> None:
    def key(values: Values) -> str:
        return _key(values["spend_date"], values["channel"], values["campaign"])

    _reject_repeats(
        result,
        key,
        lambda values: "This date, channel and campaign appear more than once. Combine the rows",
    )
    _simple(
        result,
        MarketingSpend,
        key,
        dict,
    )


def _build_reviews(result: Checked, options: Options) -> None:
    # Two people can write the same short review on the same day. Counting the
    # copies keeps both, and still matches them when the file is uploaded again.
    copies: dict[str, int] = defaultdict(int)
    records = []
    for number, values in _good_rows(result):
        text_hash = hashlib.sha256(values["body"].encode()).hexdigest()
        base = _key(values["product"], values["review_date"], values["rating"], text_hash)
        copies[base] += 1
        records.append(
            {
                "row_number": number,
                "natural_key": _key(base, copies[base]),
                "product_ref": values["product"],
                "body": values["body"],
                "rating": values["rating"],
                "review_date": values["review_date"],
            }
        )
    result.records[Review] = records


_BUILDERS: dict[str, Callable[[Checked, Options], None]] = {
    "sales": _build_sales,
    "customers": _build_customers,
    "products": _build_products,
    "subscriptions": _build_subscriptions,
    "marketing": _build_marketing,
    "reviews": _build_reviews,
}
