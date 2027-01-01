"""The six kinds of upload: their columns, and what each one unlocks."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import Any, Literal, Self

from app.imports.names import same_name, words
from app.imports.values import fits, multiply

Kind = Literal["ref", "text", "body", "date", "money", "currency", "quantity", "count", "rating"]


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: Kind
    required: bool = False
    help: str = ""
    also_called: tuple[str, ...] = ()
    # Names that are used for other things too. Only read when no other fits.
    or_else: tuple[str, ...] = ()
    # Names that systems use in two ways. Shown as possible, never suggested.
    unsure: tuple[str, ...] = ()
    allow_future: bool = False
    # A person may type one value for the whole file, such as its channel.
    one_value: bool = False
    limit: int = 200


@dataclass(frozen=True)
class Dataset:
    key: str
    label: str
    description: str
    unlocks: tuple[str, ...]
    fields: tuple[Field, ...]
    # At least one field of each group must be mapped.
    one_of: tuple[tuple[str, ...], ...] = field(default=())
    # The columns that show that a file is of this kind.
    telling: tuple[str, ...] = ()
    # The same for a file with one row for each order, where that can be.
    by_order: Self | None = None
    # And for a file with one row for each sale, without order numbers.
    by_sale: Self | None = None

    def read_as(self, row_is: str | None) -> Self:
        """The columns that count once a person said what one row is."""
        return {"order": self.by_order, "sale": self.by_sale}.get(row_is) or self

    def field(self, key: str) -> Field:
        return next(item for item in self.fields if item.key == key)


_CURRENCY = ("currency code", "order currency", "transaction currency")
_PLACES = {
    "also_called": ("area", "territory", "zone"),
    "or_else": ("state", "province", "country"),
}

_LINES = Dataset(
    key="sales",
    label="Sales",
    description="One row for each line of an order, for each order, or for each sale.",
    unlocks=("Overview", "Sales", "Products", "Customers (needs customer IDs)"),
    one_of=(("line_number", "product"), ("amount", "unit_price")),
    telling=("order_id",),
    fields=(
        Field(
            "order_id",
            "Order ID",
            "ref",
            True,
            help="The number of the order or invoice. If the file has none, say above that each "
            "row is one sale.",
            also_called=(
                "order",
                "order number",
                "order ref",
                "order code",
                "sales order",
                "sales order number",
                "amazon order id",
                "invoice",
                "invoice id",
                "invoice number",
                "bill number",
                "bill id",
                "voucher number",
                "receipt number",
            ),
            or_else=("transaction id", "transaction number"),
        ),
        Field(
            "line_number",
            "Line number",
            "ref",
            help="Tells apart two lines of one order. Needed if an order can list a product twice.",
            also_called=(
                "line",
                "line id",
                "line item",
                "line item id",
                "order line",
                "order line number",
                "order item id",
            ),
            or_else=("item number", "row id"),
        ),
        Field(
            "product",
            "Product ID",
            "ref",
            help="Use the same ID as in your Products upload.",
            also_called=(
                "sku",
                "item id",
                "item code",
                "product code",
                "product number",
                "product ref",
                "product sku",
                "stock code",
                "article number",
            ),
            or_else=("product", "item", "article", "product name", "item name"),
        ),
        Field(
            "order_date",
            "Order date",
            "date",
            True,
            also_called=(
                "invoice date",
                "bill date",
                "voucher date",
                "sale date",
                "sales date",
                "sold on",
                "purchase date",
            ),
            or_else=("date", "transaction date", "created at"),
        ),
        Field(
            "quantity",
            "Quantity",
            "quantity",
            True,
            help="Negative for a return.",
            also_called=(
                "units",
                "units sold",
                "quantity ordered",
                "quantity sold",
                "order quantity",
                "billed quantity",
            ),
        ),
        Field(
            "amount",
            "Line amount",
            "money",
            help="What the customer paid for the line, after discounts. Negative for a return.",
            also_called=(
                "amount",
                "line total",
                "net amount",
                "net sales",
                "sales",
                "sales amount",
                "price paid",
            ),
            or_else=(
                "total",
                "total amount",
                "total price",
                "revenue",
                *("net total", "gross total", "gross amount", "gross sales"),
            ),
            unsure=("item price", "item total"),
        ),
        Field(
            "unit_price",
            "Unit price",
            "money",
            help="The price of one unit. Used when the file has no line amount.",
            also_called=(
                "price each",
                "price per unit",
                "rate per unit",
                "selling price",
                "sale price",
                "unit selling price",
                "unit rate",
            ),
            or_else=("price", "rate"),
            unsure=("item price",),
        ),
        Field(
            "currency",
            "Currency",
            "currency",
            help="Needed if the file has more than one currency. Codes such as INR or USD.",
            also_called=_CURRENCY,
        ),
        Field(
            "status",
            "Order status",
            "text",
            help="We ask which ones count as sales, so cancelled orders stay out of your figures.",
            also_called=("status", "financial status", "payment status", "order state"),
        ),
        Field(
            "cancelled_on",
            "Order cancelled on",
            "date",
            help="An order with a date here does not count.",
            also_called=(
                "cancelled at",
                "cancelled on",
                "cancellation date",
                "cancelled date",
            ),
        ),
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            also_called=(
                "customer number",
                "customer code",
                "client id",
                "client code",
                "account id",
            ),
            or_else=("customer",),
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="What the goods cost you. Unlocks profit.",
            also_called=("cost price", "unit cost price", "purchase price"),
            or_else=("cost", "cogs"),
        ),
        Field(
            "discount",
            "Discount amount",
            "money",
            help="The discount on the line, as an amount or a percentage.",
            also_called=(
                "discount",
                "discount value",
                "discount percent",
                "discount rate",
                "line discount",
            ),
        ),
        Field("region", "Region", "text", one_value=True, **_PLACES),
        Field(
            "channel",
            "Channel",
            "text",
            also_called=("sales channel", "order source", "marketplace"),
            or_else=("source", "store", "platform"),
            one_value=True,
        ),
        Field(
            "campaign",
            "Campaign",
            "text",
            also_called=("campaign name", "promo", "promotion"),
            one_value=True,
        ),
    ),
)

CUSTOMERS = Dataset(
    key="customers",
    label="Customers",
    description="One row for each customer.",
    unlocks=("Customer details",),
    telling=("customer_id", "signup_date"),
    fields=(
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            True,
            also_called=(
                "customer number",
                "customer code",
                "client id",
                "client code",
                "account id",
            ),
            or_else=("customer", "id"),
        ),
        Field(
            "signup_date",
            "Sign-up date",
            "date",
            also_called=(
                "signup",
                "signed up on",
                "joined",
                "joining date",
                "registration date",
                "registered on",
                "customer since",
            ),
            or_else=("created", "created at", "created on"),
        ),
        Field("region", "Region", "text", one_value=True, **_PLACES),
        Field(
            "segment",
            "Segment",
            "text",
            also_called=("customer type", "customer group", "customer segment"),
            or_else=("type", "tier", "group"),
            one_value=True,
        ),
    ),
)

PRODUCTS = Dataset(
    key="products",
    label="Products",
    description="One row for each product you sell.",
    unlocks=("Sales by category", "Profit (needs unit costs)"),
    telling=("product_id", "name"),
    fields=(
        Field(
            "product_id",
            "Product ID",
            "ref",
            True,
            also_called=(
                "sku",
                "item id",
                "item code",
                "product code",
                "product number",
                "product sku",
                "stock code",
            ),
            or_else=("id", "product"),
        ),
        Field(
            "name",
            "Name",
            "text",
            True,
            also_called=("product name", "product title", "item name", "title"),
            or_else=("description",),
            limit=500,
        ),
        Field(
            "category",
            "Category",
            "text",
            also_called=("product category", "department"),
            or_else=("type", "product type", "group"),
            one_value=True,
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="Used for profit when a sales line has no cost of its own.",
            also_called=("cost price", "purchase price"),
            or_else=("cost", "cogs"),
        ),
        Field(
            "currency",
            "Currency",
            "currency",
            help="Only if amounts are in more than one currency. Codes such as INR or USD.",
            also_called=_CURRENCY,
        ),
    ),
)

SUBSCRIPTIONS = Dataset(
    key="subscriptions",
    label="Subscriptions",
    description="One row for each subscription, including ended ones.",
    unlocks=("Churn", "Who may cancel next"),
    telling=("start_date", "end_date", "plan"),
    fields=(
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            True,
            also_called=("subscriber id", "customer number", "client id", "account id"),
            or_else=("customer", "subscriber"),
        ),
        Field(
            "start_date",
            "Start date",
            "date",
            True,
            allow_future=True,
            also_called=("start", "started", "started on", "subscribed on", "subscription start"),
            or_else=("created at",),
        ),
        Field(
            "end_date",
            "End date",
            "date",
            allow_future=True,
            help="Leave empty while the subscription is active.",
            also_called=(
                "end",
                "ended",
                "ended on",
                "cancelled",
                "cancelled on",
                "cancelled at",
                "churn date",
                "subscription end",
            ),
        ),
        Field(
            "plan",
            "Plan",
            "text",
            also_called=("plan name", "subscription plan"),
            or_else=("product", "tier"),
            one_value=True,
        ),
        Field(
            "price",
            "Price",
            "money",
            help="Per billing period.",
            also_called=("mrr", "monthly price", "plan price", "fee"),
            or_else=("amount",),
        ),
        Field(
            "currency",
            "Currency",
            "currency",
            help="Only if amounts are in more than one currency. Codes such as INR or USD.",
            also_called=_CURRENCY,
        ),
    ),
)

MARKETING = Dataset(
    key="marketing",
    label="Marketing",
    description="One row for each day, channel and campaign.",
    unlocks=("Marketing",),
    telling=("spend", "impressions", "clicks", "campaign", "attributed_revenue"),
    fields=(
        Field("spend_date", "Date", "date", True, also_called=("day", "report date", "spend date")),
        Field(
            "channel",
            "Channel",
            "text",
            True,
            also_called=("platform", "network", "marketing channel"),
            or_else=("source",),
            one_value=True,
        ),
        Field(
            "spend",
            "Spend",
            "money",
            True,
            also_called=("amount spent", "ad spend", "total spend"),
            or_else=("cost",),
        ),
        Field("campaign", "Campaign", "text", also_called=("campaign name",), one_value=True),
        Field("impressions", "Impressions", "count", also_called=("views",)),
        Field("clicks", "Clicks", "count", also_called=("link clicks",)),
        Field("conversions", "Conversions", "count", or_else=("purchases", "orders", "results")),
        Field(
            "attributed_revenue",
            "Attributed revenue",
            "money",
            help="Sales your ad platform credits to this spend. Needed for return on spend.",
            also_called=("conversion value", "purchase value", "total conversion value"),
            or_else=("revenue",),
        ),
        Field(
            "currency",
            "Currency",
            "currency",
            help="Only if amounts are in more than one currency. Codes such as INR or USD.",
            also_called=_CURRENCY,
        ),
    ),
)

REVIEWS = Dataset(
    key="reviews",
    label="Reviews",
    description="One row for each customer review.",
    unlocks=("Review themes",),
    telling=("body",),
    fields=(
        Field(
            "product",
            "Product ID",
            "ref",
            True,
            also_called=("sku", "product code", "item id", "item code"),
            or_else=("product", "item", "product name"),
        ),
        Field(
            "body",
            "Review text",
            "body",
            True,
            also_called=("review", "review body", "review content", "review comment"),
            or_else=("text", "comment", "feedback", "content"),
        ),
        Field(
            "rating", "Rating", "rating", also_called=("stars", "star rating"), or_else=("score",)
        ),
        Field(
            "review_date",
            "Date",
            "date",
            also_called=("review date", "posted on"),
            or_else=("created at",),
        ),
    ),
)

# What only the line of an order has.
OF_A_LINE = ("line_number", "product", "quantity", "unit_price", "unit_cost")
_ORDER_AMOUNT = Field(
    "amount",
    "Order amount",
    "money",
    help="What the customer paid for the order, after discounts. Negative for a credit note.",
    also_called=(
        *("order total", "order value", "invoice amount", "invoice total", "invoice value"),
        *("bill amount", "bill total", "bill value", "voucher amount", "receipt amount"),
        *("net amount", "net sales", "net total", "subtotal", "sub total"),
        *("taxable value", "taxable amount", "grand total", "gross total", "gross amount"),
        *("gross sales", "total", "total amount", "total price", "total sales", "sales"),
        *("sales amount", "amount paid", "price paid", "revenue"),
    ),
)


def _of_an_order(field: Field) -> Field:
    if field.key == "amount":
        return _ORDER_AMOUNT
    return replace(field, help=field.help.replace("on the line", "on the order"))


# What an order is called that has no number. It reads well after the word "Order".
WITHOUT_NUMBER = "without number "


def _of_a_sale(field: Field) -> Field:
    help_text = field.help
    for old, new in (("no line amount", "no amount"), ("the line", "the sale")):
        help_text = help_text.replace(old, new)
    return replace(field, label=field.label.replace("Line amount", "Sale amount"), help=help_text)


SALES = replace(
    _LINES,
    by_sale=replace(
        _LINES,
        one_of=tuple(group for group in _LINES.one_of if "product" not in group),
        fields=tuple(
            replace(_of_a_sale(item), required=item.required or item.key == "product")
            for item in _LINES.fields
            if item.key not in ("order_id", "line_number")
        ),
    ),
    by_order=replace(
        _LINES,
        one_of=(("amount",),),
        fields=tuple(_of_an_order(item) for item in _LINES.fields if item.key not in OF_A_LINE),
    ),
)

DATASETS: dict[str, Dataset] = {
    item.key: item for item in (SALES, CUSTOMERS, PRODUCTS, SUBSCRIPTIONS, MARKETING, REVIEWS)
}


# --- Suggestions --------------------------------------------------------------

_TOTALS = ("total", "total amount", "total price")
_BESIDE_A_TOTAL = {
    *("shipping", "delivery", "freight", "tax", "taxes", "gst", "cgst", "sgst", "igst", "vat"),
    *("subtotal", "lineitem"),
}
_BEFORE_TAX = {"net", "subtotal", "sub", "taxable"}


def total_of_an_order(header: str, headers: list[str], *, by_order: bool = False) -> bool:
    """A column called Total, in a file that lists shipping or tax beside it. With
    one row for each order, that goes for every amount that is not called net."""
    if by_order:
        if not _BEFORE_TAX.isdisjoint(words(header)):
            return False
    elif not any(same_name(header, name) for name in _TOTALS):
        return False
    return not _BESIDE_A_TOTAL.isdisjoint(word for name in headers for word in words(name))


@dataclass(frozen=True)
class Suggestion:
    """A starting point that the person confirms."""

    mapping: dict[str, str]
    # Fields for which several columns would do. The person has to say which.
    unclear: dict[str, list[str]]
    # The layout of a system whose own help describes it.
    known: bool = False


# Shopify's own help lists these headings. "Name" is its order number.
_SHOPIFY = {
    "order_id": "Name",
    "order_date": "Created at",
    "quantity": "Lineitem quantity",
    "product": "Lineitem sku",
    "unit_price": "Lineitem price",
    "status": "Financial Status",
    "cancelled_on": "Cancelled at",
    "currency": "Currency",
}

Cells = Sequence[Sequence[Any]]


def suggest(dataset: Dataset, headers: list[str], rows: Cells = ()) -> Suggestion:
    """Matches names, and then looks whether the first rows can hold such values.
    Each column is used once."""
    if dataset is SALES and set(_SHOPIFY.values()) <= set(headers):
        mapping = dict(_SHOPIFY)
        place = headers.index("Lineitem sku")
        if not all(cells[place] for cells in rows) and "Lineitem name" in headers:
            mapping["product"] = "Lineitem name"  # many shops use no SKUs
        return Suggestion(mapping, {}, known=True)

    def cells_of(header: str) -> list[Any]:
        place = headers.index(header)
        return [cells[place] for cells in rows]

    mapping: dict[str, str] = {}
    unclear: dict[str, list[str]] = {}
    for names_of in (
        lambda item: (item.label, item.key),
        lambda item: item.also_called,
        lambda item: item.or_else,
    ):
        for item in dataset.fields:
            if item.key in mapping or item.key in unclear:
                continue
            found = [
                header
                for header in headers
                if header not in mapping.values()
                and any(same_name(header, name) for name in names_of(item))
                and not (item.key == "amount" and total_of_an_order(header, headers))
                and fits(item.kind, cells_of(header))
            ]
            if len(found) == 1:
                mapping[item.key] = found[0]
            elif found:
                unclear[item.key] = found
    if dataset is SALES and "unit_price" in mapping and "amount" in mapping:
        # Next to a price, a total can be for the line or with tax and shipping.
        columns = [mapping.get(key) for key in ("quantity", "unit_price", "amount")]
        if any(same_name(mapping["amount"], name) for name in _TOTALS) and not (
            columns[0] and multiply(list(zip(*map(cells_of, columns), strict=True)))
        ):
            unclear["amount"] = [mapping.pop("amount")]
    if dataset is SALES.by_order:
        # Several sums of one order, or one that can include tax: a person has to say.
        mapping.pop("amount", None)
        unclear.pop("amount", None)
        item = dataset.field("amount")
        found = [
            header
            for header in headers
            if header not in mapping.values()
            and any(same_name(header, name) for name in (item.label, item.key, *item.also_called))
            and fits(item.kind, cells_of(header))
        ]
        if len(found) == 1 and not total_of_an_order(found[0], headers, by_order=True):
            mapping["amount"] = found[0]
        elif found:
            unclear["amount"] = found
    for item in dataset.fields:
        if item.key in mapping or item.key in unclear:
            continue
        found = [
            header
            for header in headers
            if header not in mapping.values()
            and any(same_name(header, name) for name in item.unsure)
        ]
        if found:
            unclear[item.key] = found
    return Suggestion(mapping, unclear)


def suggest_mapping(dataset: Dataset, headers: list[str]) -> dict[str, str]:
    return suggest(dataset, headers).mapping


def mapping_problems(
    dataset: Dataset,
    headers: list[str],
    mapping: dict[str, str],
    fixed: dict[str, str] | None = None,
    row_is: str | None = None,
) -> list[str]:
    """`fixed` has the values that a person typed for the whole file."""
    fixed = fixed or {}
    problems = []
    labels_of_all = {item.key: item.label for item in dataset.fields}
    dataset = dataset.read_as(row_is)
    known = {item.key for item in dataset.fields}
    typed = {item.key for item in dataset.fields if item.one_value}
    for key in fixed:
        if key not in typed:
            problems.append("Only text such as a channel can be one value for the whole file.")
        elif key in mapping:
            label = dataset.field(key).label
            problems.append(f"{label} has a column and a value for the whole file. Choose one.")
    for key, header in mapping.items():
        if key not in known and key in labels_of_all:
            kind = "without order numbers" if row_is == "sale" else "with one row for each order"
            problems.append(f"A file {kind} has no {labels_of_all[key]}. Leave it empty.")
        elif key not in known:
            problems.append(f"{dataset.label} has no field called {key}.")
        elif header not in headers:
            problems.append(f"The file has no column called {header}.")
    for item in dataset.fields:
        if item.required and item.key not in mapping and item.key not in fixed:
            problems.append(f"Choose the column for {item.label}.")
    for group in dataset.one_of:
        if not any(key in mapping for key in group):
            labels = " or ".join(dataset.field(key).label for key in group)
            problems.append(f"Choose the column for {labels}.")
    repeated = {header for header in mapping.values() if list(mapping.values()).count(header) > 1}
    problems.extend(f"The column {header} is used twice." for header in sorted(repeated))
    if "order_id" in known and mapping.get("order_id") in {None, *repeated}:
        problems.append(
            "If the file has no order numbers, choose “One sale, no order number” as what "
            "one row is."
        )
    return problems
