"""Columns that can be read two ways, although every cell in them is fine.

A cost of 180 can be for one unit or for all three. A cancelled order looks like
any other row. Nothing in the file settles these, and a wrong reading gives a
wrong figure without any error, so the person who knows the file is asked.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.core.numbers import money_per, plain
from app.imports.columns import Columns, is_called
from app.imports.datasets import SALES, WITHOUT_NUMBER, Dataset, total_of_an_order
from app.imports.names import about_purchases, currency_in, words
from app.imports.parsing import Share
from app.imports.reader import FileProblem

MAX_STATUSES = 30
# A few odd orders in a file of thousands must not hide what all others show.
NEARLY_ALL = Decimal("0.8")
# A line without a status, in the answers.
NO_STATUS = ""

Values = Mapping[str, Any]


class Answers(BaseModel):
    """What the person said about their file. None where nothing was asked."""

    model_config = ConfigDict(extra="forbid")

    # Which order statuses are sales.
    statuses: (
        Annotated[
            dict[Annotated[str, StringConstraints(max_length=200)], bool], Field(max_length=100)
        ]
        | None
    ) = None
    # What one row is. A line of an order, unless the person says otherwise. A sale
    # is an order of its own that has no number.
    row_is: Literal["line", "order", "sale"] | None = None
    # Rows without an order number: lines of the order above, or mistakes.
    blank_is: Literal["above", "missing"] | None = None
    amount_is: Literal["line", "order"] | None = None
    # Whether the unit price is from before or after the discount.
    price_is: Literal["before", "after"] | None = None
    discount_is: Literal["amount", "share", "percent"] | None = None
    # None of the two: the person is not sure, so the costs stay out.
    cost_is: Literal["unit", "line", "none"] | None = None


def find_doubts(rows: list[Values], mapping: dict[str, str], answers: Answers) -> list[dict]:
    """The questions that are still open. `rows` has every row of a sales file,
    with None for a cell that is empty or could not be read."""
    asked = [
        _statuses(rows, mapping, answers),
        _amount(rows, mapping, answers),
        _discount(rows, mapping, answers) or _price(rows, mapping, answers),
        _cost(rows, mapping, answers),
    ]
    return [question for question in asked if question]


def _question(field: str, prompt: str, options: Iterable[tuple[str, str]], **more: Any) -> dict:
    listed = [{"value": value, "label": label} for value, label in options]
    return {"field": field, "prompt": prompt, "options": listed, **more}


def _written(value: Decimal) -> str:
    """For a question. Cents are enough there."""
    if value.as_tuple().exponent < -2:
        value = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    whole, dot, part = plain(value).partition(".")
    return f"{int(whole):,}{dot}{part}" if whole != "-0" else f"{whole}{dot}{part}"


def _statuses(rows: list[Values], mapping: dict[str, str], answers: Answers) -> dict | None:
    if "status" not in mapping:
        return None
    orders: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row["order_id"] is not None:
            orders[row["status"] or NO_STATUS].add(row["order_id"])
    named = [status for status in orders if status != NO_STATUS]
    if not named:
        return None
    if len(named) > MAX_STATUSES:
        raise FileProblem(
            f"The column {mapping['status']} has {len(named):,} different values, so it is not "
            "an order status. Choose another column for it, or none."
        )
    if set(orders) <= set(answers.statuses or {}):
        return None
    named.sort(key=lambda status: -len(orders[status]))
    return _question(
        "statuses",
        f"Which of these count as sales? They are the values in {mapping['status']}.",
        [("yes", "Counts as a sale"), ("no", "Does not count")],
        items=[
            {
                "value": status,
                "label": f"{status or 'No status'} ({len(orders[status]):,} "
                f"{'order' if len(orders[status]) == 1 else 'orders'})",
            }
            for status in [*named, *([NO_STATUS] if NO_STATUS in orders else [])]
        ],
    )


def _amount(rows: list[Values], mapping: dict[str, str], answers: Answers) -> dict | None:
    """Many systems write the total of the order on its first row, or on every row."""
    if "amount" not in mapping or answers.row_is == "order":
        return None
    column = mapping["amount"]
    if answers.amount_is == "order":
        raise FileProblem(
            f"{column} is the amount of a whole order, and figures need the amount of each row. "
            "Choose the column with the line amount or the unit price instead."
        )
    if answers.amount_is:
        return None
    orders: dict[str, list[Decimal | None]] = defaultdict(list)
    for row in rows:
        if row["order_id"] is not None:
            orders[row["order_id"]].append(row["amount"])
    # An order without any amount shows nothing. It was often cancelled.
    several = {order: found for order, found in orders.items() if len(found) > 1 and any(found)}
    on_first = [order for order, found in several.items() if found[0] and not any(found[1:])]
    if several and len(on_first) >= NEARLY_ALL * len(several):
        order = on_first[0]
        first, many = several[order][0], len(several[order])
        return _question(
            "amount_is",
            f"Order {order} has {many} rows, and only the first has a value in {column}: "
            f"{_written(first)}. What is that?",
            [
                ("line", "The amount of that row alone. The others are missing"),
                ("order", "The amount of the whole order"),
            ],
        )
    known = {
        order: [amount for amount in found if amount is not None]
        for order, found in several.items()
    }
    known = {order: amounts for order, amounts in known.items() if len(amounts) > 1}
    same = [order for order, amounts in known.items() if len(set(amounts)) == 1]
    if len(same) > 1 and len(same) >= NEARLY_ALL * len(known):
        order = same[0]
        first, many = known[order][0], len(known[order])
        return _question(
            "amount_is",
            f"Order {order} has {many} rows, and {column} says {_written(first)} on each. "
            "What is that?",
            [
                ("line", f"The amount of each row, so {_written(first * many)} for the order"),
                ("order", "The amount of the whole order, repeated on each row"),
            ],
        )
    return None


def _which(row: Values) -> str:
    """How a person finds this row in the file."""
    if not str(row["order_id"]).startswith(WITHOUT_NUMBER):
        return f"Order {row['order_id']}"
    day: date | None = row["order_date"]
    what = row["product"] or row["category"]
    if day is None or what is None:
        return "One sale"
    return f"The sale of {what} on {written_day(day)}"


def written_day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def _sold(row: Values) -> str:
    if row["amount"] is None:
        price = _written(row["unit_price"])
        return f"{_which(row)} has {_written(row['quantity'])} at a price of {price}"
    was = "was sold for" if _which(row).startswith("Order") else "was for"
    return f"{_which(row)} {was} {_written(row['amount'])}"


def _has_price(row: Values) -> bool:
    return row["amount"] is not None or None not in (row["quantity"], row["unit_price"])


def _discount(rows: list[Values], mapping: dict[str, str], answers: Answers) -> dict | None:
    """0.2 can be 20 paise or 20%. A cell with a % sign says so itself."""
    if "discount" not in mapping or answers.discount_is:
        return None
    column = mapping["discount"]
    plain_ones = [row for row in rows if isinstance(row["discount"], Decimal) and row["discount"]]
    named_percent = not {"percent", "rate"}.isdisjoint(words(column))
    small = all(row["discount"] <= 1 for row in plain_ones)
    if not plain_ones or not (small or named_percent):
        return None
    readable = [row for row in plain_ones if _has_price(row)]
    if not readable:
        return None  # each of these rows is refused already
    row = next((row for row in readable if row["discount"] < 1), readable[0])
    value = row["discount"]

    def before(discount: Decimal | None) -> str:
        """Only where the amount is known. Next to a unit price it is not yet."""
        if row["amount"] is None or discount is None:
            return ""
        return f", so {_written(abs(row['amount']) + discount)} before the discount"

    def as_share(part: Decimal) -> str:
        found = None if part >= 1 or not row["amount"] else share_of(row["amount"], part)
        return f"{_written(part * 100)}% off{before(found)}"

    options = [("amount", f"{plain(value)} in money{before(value)}")]
    if small:
        options.append(("share", f"A share: {as_share(value)}"))
    if named_percent:
        options.append(("percent", as_share(value.scaleb(-2))))
    return _question(
        "discount_is", f"{_sold(row)}, and {column} says {plain(value)}. What is that?", options
    )


def share_of(amount: Decimal, part: Decimal) -> Decimal:
    """The discount on a line that was sold for `amount` after it."""
    return money_per(abs(amount) * part, 1 - part)


def discount_as_read(value: Decimal | Share | None, answers: Answers) -> Decimal | Share | None:
    if isinstance(value, Decimal) and answers.discount_is in ("share", "percent"):
        return Share(value if answers.discount_is == "share" else value.scaleb(-2))
    return value


def _price(rows: list[Values], mapping: dict[str, str], answers: Answers) -> dict | None:
    """Whether the discount still has to come off quantity times unit price."""
    if "amount" in mapping or "unit_price" not in mapping or "discount" not in mapping:
        return None
    if answers.price_is:
        return None
    for row in rows:
        found = discount_as_read(row["discount"], answers)
        size = found.part if isinstance(found, Share) else found
        if not size or not row["quantity"] or not row["unit_price"]:
            continue
        full = row["quantity"] * row["unit_price"]
        if isinstance(found, Share):
            off, shown = abs(full) * size, f"{_written(size * 100)}%"
        else:
            off, shown = size, _written(size)
        paid = full - off if full > 0 else full + off
        return _question(
            "price_is",
            f"{_sold(row)}, with a discount of {shown}. What did the customer pay?",
            [
                ("before", f"{_written(paid)}. The discount still has to be taken off"),
                ("after", f"{_written(full)}. The discount is already taken off the price"),
            ],
        )
    return None


_ONE_UNIT = {"unit", "each", "per", "price"}
_ALL_UNITS = {"total", "line", "all", "extended"}


def _cost(rows: list[Values], mapping: dict[str, str], answers: Answers) -> dict | None:
    if "unit_cost" not in mapping or answers.cost_is:
        return None
    column = mapping["unit_cost"]
    named = set(words(column))
    known, lost, fit = _sold_below_cost(rows)
    if not fit:
        return _cost_above_price(column, known, lost)
    if named & _ONE_UNIT and not named & _ALL_UNITS:
        return None
    several = [
        row for row in rows if row["unit_cost"] and row["quantity"] and abs(row["quantity"]) != 1
    ]
    if not several:
        return None  # one unit is the whole line
    row = next((row for row in several if row["quantity"] > 1), several[0])
    many, cost = abs(row["quantity"]), abs(row["unit_cost"])
    return _question(
        "cost_is",
        f"{_which(row)} has {_written(many)} units, and {column} says {_written(cost)}. "
        "What is that?",
        [
            ("unit", f"The cost of one unit, so {_written(many * cost)} for the {_written(many)}"),
            ("line", f"The cost of all {_written(many)} together"),
        ],
    )


def costs_fit(known: int, lost: int, cost: Decimal, paid: Decimal) -> bool:
    """Whether the costs can be costs of these sales. Most sales at a loss, and goods for
    more than twice what they were sold for, are the sign of a wrong column."""
    return lost * 2 <= known or cost <= paid * 2


def _sold_below_cost(rows: list[Values]) -> tuple[list[Values], list[Values], bool]:
    """The sales with a cost, those of them that would lose money if it is the cost of
    one unit, and whether that can be true."""

    def paid(row: Values) -> Decimal | None:
        if row["amount"] is not None or row["unit_price"] is None:
            return row["amount"]
        return row["quantity"] * row["unit_price"]

    known = [
        row
        for row in rows
        if row["unit_cost"] and row["quantity"] and row["quantity"] > 0 and (paid(row) or 0) > 0
    ]
    lost = [row for row in known if row["quantity"] * row["unit_cost"] > paid(row)]
    cost = sum((row["quantity"] * row["unit_cost"] for row in known), Decimal(0))
    return known, lost, costs_fit(len(known), len(lost), cost, sum(map(paid, known), Decimal(0)))


def _cost_above_price(column: str, known: list[Values], lost: list[Values]) -> dict:
    """Most sales would lose money. That is rare in a shop and common in a file whose
    cost is something else, so the heading is not believed without asking."""
    row = next((row for row in lost if row["quantity"] > 1), lost[0])
    many, cost = row["quantity"], row["unit_cost"]
    units = "1 unit" if many == 1 else f"{_written(many)} units"
    price = f"for {_written(row['amount'])}"
    if row["amount"] is None:
        price = f"at a price of {_written(row['unit_price'])}"
    one = "The cost of one unit"
    if many != 1:
        one += f", so {_written(many * cost)} for the {_written(many)}"
    return _question(
        "cost_is",
        f"In {len(lost):,} of {len(known):,} rows, the goods would have cost more than they were "
        f"sold for. {_which(row)} has {units} {price}, and {column} says {_written(cost)}. What is "
        "that?",
        [
            ("unit", f"{one}. These were sold at a loss"),
            *([("line", f"The cost of all {_written(many)} together")] if many != 1 else []),
            ("none", "I am not sure. Leave the costs out, so that no profit is shown"),
        ],
    )


def find_warnings(
    dataset: Dataset, headers: list[str], mapping: dict[str, str], currency: str
) -> list[str]:
    """What could make the figures wrong although every row is fine. `headers`
    are the columns that hold something."""
    keys = {item.key for item in dataset.fields}
    unused = [name for name in headers if name not in mapping.values()]
    found: list[str] = []

    def not_used(names: Iterable[str], consequence: str) -> None:
        found.extend(f"The column {name} is not used. {consequence}" for name in names)

    def called(key: str) -> list[str]:
        """Unused columns with a name that this field, still open, goes by."""
        if key not in keys or key in mapping:
            return []
        item = dataset.field(key)
        names = (item.label, item.key, *item.also_called, *item.or_else)
        return [header for header in unused if is_called(header, names)]

    not_used(called("currency"), f"Every amount will be read as {currency}.")
    if "currency" not in mapping:
        found.extend(
            f"The column {header} says {currency_in(header)}, but its amounts will be read as "
            f"{currency}."
            for key, header in mapping.items()
            if dataset.field(key).kind == "money" and currency_in(header) not in (None, currency)
        )
    if dataset.key != SALES.key:
        return found
    by_order = dataset is SALES.by_order
    if by_order:
        found.append(
            "These orders come without products, so units, profit and every figure about products "
            "will leave them out."
        )
    if dataset is SALES.by_sale:
        found.append(
            "This file has no order numbers, so each row counts as one order. If somebody bought "
            "several of these rows together, the number of orders is too high and the average "
            "order value too low."
        )
    not_used([*called("status"), *called("cancelled_on")], "Cancelled orders would count as sales.")
    not_used(
        [name for name in unused if any(word.startswith("refund") for word in words(name))],
        "Refunds in it will not be taken off.",
    )
    if "amount" in mapping:
        if total_of_an_order(mapping["amount"], Columns(headers), by_order=by_order):
            better = "amount without them" if by_order else "amount of each line"
            found.append(
                f"The column {mapping['amount']} may include shipping or tax. If the file has the "
                f"{better}, choose that."
            )
    else:
        found.append(
            "The file has no line amounts, so each is worked out as quantity times unit price."
        )
        if "discount" not in mapping:
            not_used(
                [name for name in unused if "discount" in words(name)],
                "Discounts in it will not be taken off.",
            )
    found.extend(
        f"The column {name} suggests that this file lists what you bought, not what you sold."
        for name in headers
        if about_purchases(name)
    )
    return found


# Tax, shipping and usual discounts explain less than this.
FAR_OFF = 2


def find_misfits(rows: Iterable[tuple[int, Values]], mapping: Mapping[str, str]) -> list[str]:
    """Columns in which every number is fine, and which do not fit together in most
    rows. One of them is then probably not what it was chosen for."""
    sold = [row for row in rows if row[1]["counts"] and row[1]["amount"] and row[1]["quantity"]]
    return [text for text in (_price_misfit(sold, mapping), _cost_misfit(sold, mapping)) if text]


def _price_misfit(sold: list[tuple[int, Values]], mapping: Mapping[str, str]) -> str | None:
    if "amount" not in mapping:
        return None  # it was worked out from the price
    priced = [row for row in sold if row[1]["unit_price"]]
    odd = []
    for number, row in priced:
        full = abs(row["quantity"] * row["unit_price"])
        paid = abs(row["amount"]) + (row["discount"] or 0)
        if not full / FAR_OFF <= paid <= full * FAR_OFF:
            odd.append((number, row))
    if len(odd) * 2 <= len(priced):
        return None
    number, row = odd[0]
    amount, many = mapping["amount"], row["quantity"]
    return (
        f"In {len(odd):,} of {len(priced):,} rows, {amount} does not fit {mapping['quantity']} "
        f"times {mapping['unit_price']}. Row {number} says {_written(row['amount'])}, but "
        f"{_written(many)} times {_written(row['unit_price'])} is "
        f"{_written(many * row['unit_price'])}. Revenue uses {amount}, so make sure that it is "
        "the amount of the whole row."
    )


def _cost_misfit(sold: list[tuple[int, Values]], mapping: Mapping[str, str]) -> str | None:
    def cost(row: Values) -> Decimal | None:
        if row["unit_cost"] is None:
            return row["total_cost"]
        return row["quantity"] * row["unit_cost"]

    known = [(number, row) for number, row in sold if row["quantity"] > 0 and cost(row)]
    odd = [(number, row) for number, row in known if cost(row) > row["amount"]]
    if len(odd) * 2 <= len(known):
        return None
    number, row = odd[0]
    column, total = mapping["unit_cost"], _written(cost(row))
    if row["unit_cost"] is None:
        what, how = "the cost of the whole row", f"the cost is {total}"
    else:
        what = "the cost of one unit"
        how = f"{_written(row['quantity'])} times {_written(row['unit_cost'])} is {total}"
    return (
        f"In {len(odd):,} of {len(known):,} rows, the goods cost more than they were sold for, so "
        f"profit will be too low if {column} is not {what}. In row {number}, {how}, and the sale "
        f"was {_written(row['amount'])}. If you are not sure, leave {column} empty."
    )
