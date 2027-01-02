"""Checks every row of a file and builds the records to store.

A row is either fully understood or rejected with a reason. Rows are never
repaired, and a rejected row is reported wherever it would have counted.
"""

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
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
from app.imports import parsing
from app.imports.datasets import Dataset, Field
from app.imports.parsing import Cell, CellError
from app.imports.reader import FileProblem, Table

Values = dict[str, Any]
Records = dict[type[Versioned], list[Values]]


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


@dataclass
class Checked:
    questions: list[dict[str, Any]] = field(default_factory=list)
    errors: list[RowError] = field(default_factory=list)
    rows: list[tuple[int, Values]] = field(default_factory=list)
    records: Records = field(default_factory=dict)
    row_count: int = 0

    @property
    def rejected_count(self) -> int:
        return len({error.row_number for error in self.errors})


def check(dataset: Dataset, table: Table, options: Options) -> Checked:
    rows = []
    for item in table.rows:
        if len(rows) >= options.max_rows:
            raise FileProblem(f"This file has more than {options.max_rows:,} rows. Split it up.")
        rows.append(item)
    if not rows:
        raise FileProblem("This file has a heading row but no data.")

    position = {key: table.headers.index(header) for key, header in options.mapping.items()}
    mapped = [item for item in dataset.fields if item.key in position]
    result = Checked(row_count=len(rows))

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
            options.currency,
        )
        if question:
            result.questions.append(question)
    if result.questions:
        return result

    needed = {item.key for item in dataset.fields if item.required}
    if dataset.one_of:
        # The first mapped field of the group identifies the row, so it is needed too.
        needed |= {next(key for key in group if key in position) for group in dataset.one_of}

    for number, cells in rows:
        values: Values = {item.key: None for item in dataset.fields}
        failed = False
        for item in mapped:
            cell = cells[position[item.key]]
            try:
                value = _convert(item, cell, date_format, decimal_mark, options)
                if value is None and item.key in needed:
                    raise CellError("This is empty")
                values[item.key] = value
            except CellError as problem:
                failed = True
                result.errors.append(
                    RowError(number, options.mapping[item.key], _shown(cell), str(problem))
                )
        if not failed:
            result.rows.append((number, values))

    _BUILDERS[dataset.key](result, options)
    bad = {error.row_number for error in result.errors}
    result.rows = [row for row in result.rows if row[0] not in bad]
    result.errors.sort(key=lambda error: error.row_number)
    return result


def _cells(rows: list, position: dict[str, int], mapped: list[Field], kinds: set[str]) -> Iterable:
    columns = [position[item.key] for item in mapped if item.kind in kinds]
    return (cells[column] for _, cells in rows for column in columns)


def _shown(cell: Cell) -> str | None:
    return None if cell is None else str(cell)[:200]


def _convert(item: Field, cell: Cell, date_format: str, mark: str, options: Options) -> Any:
    match item.kind:
        case "ref":
            return parsing.as_ref(cell)
        case "text":
            return parsing.as_text(cell)
        case "body":
            return parsing.as_text(cell, parsing.MAX_BODY)
        case "date":
            found = parsing.parse_date(cell, date_format, options.timezone, options.today)
            if found and not item.allow_future and found > parsing.latest_allowed(options.today):
                raise CellError("This date is in the future")
            return found
    number = parsing.parse_number(cell, mark, options.currency)
    if number is None:
        return None
    if item.kind in ("count", "rating") and number < 0:
        raise CellError("This cannot be negative")
    if item.key in ("unit_cost", "price", "spend", "discount") and number < 0:
        raise CellError("This cannot be negative")
    return number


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
    return _key(values["order_id"], "product", values["product"])


_ORDER_FACTS = {
    "order_date": "date",
    "customer_id": "customer",
    "region": "region",
    "channel": "channel",
    "campaign": "campaign",
}


def _build_sales(result: Checked, options: Options) -> None:
    for number, values in result.rows:
        quantity: Decimal = values["quantity"]
        amount: Decimal = values["amount"]
        if quantity < 0 < amount:
            reason = "The quantity is negative but the amount is not. A return needs both negative"
        elif amount < 0 < quantity:
            reason = (
                "The amount is negative but the quantity is not. For a return, make the quantity "
                "negative. For a refund with nothing sent back, use quantity 0"
            )
        else:
            continue
        result.errors.append(
            RowError(number, options.mapping["amount"], _shown(str(amount)), reason)
        )

    _reject_repeats(
        result,
        line_key,
        lambda values: (
            f"Order {values['order_id']} has line {values['line_number']} more than once"
            if values["line_number"] is not None
            else f"Order {values['order_id']} lists {values['product']} more than once. "
            "Add a line number column, or combine the rows"
        ),
    )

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
                "currency": options.currency,
            }
        )
        line_records.extend(
            {
                "row_number": number,
                "natural_key": line_key(values),
                "order_ref": order_id,
                "line_number": values["line_number"],
                "product_ref": values["product"],
                "quantity": values["quantity"],
                "amount": values["amount"],
                "unit_cost": values["unit_cost"],
                "discount": values["discount"],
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
            "currency": options.currency,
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
            "currency": options.currency,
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
        lambda values: {**values, "currency": options.currency},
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
