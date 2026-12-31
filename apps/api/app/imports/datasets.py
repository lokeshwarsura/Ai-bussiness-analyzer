"""The six kinds of upload: their columns, and what each one unlocks."""

import re
from dataclasses import dataclass, field
from typing import Literal

Kind = Literal["ref", "text", "body", "date", "money", "currency", "quantity", "count", "rating"]


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: Kind
    required: bool = False
    help: str = ""
    also_called: tuple[str, ...] = ()
    allow_future: bool = False


@dataclass(frozen=True)
class Dataset:
    key: str
    label: str
    description: str
    unlocks: tuple[str, ...]
    fields: tuple[Field, ...]
    # At least one field of each group must be mapped.
    one_of: tuple[tuple[str, ...], ...] = field(default=())

    def field(self, key: str) -> Field:
        return next(item for item in self.fields if item.key == key)


_CURRENCY = ("currency code", "order currency", "transaction currency")

SALES = Dataset(
    key="sales",
    label="Sales",
    description="One row for each line of an order.",
    unlocks=("Overview", "Sales", "Products", "Customers (needs customer IDs)"),
    one_of=(("line_number", "product"), ("amount", "unit_price")),
    fields=(
        Field(
            "order_id",
            "Order ID",
            "ref",
            True,
            also_called=(
                "order",
                "order no",
                "order number",
                "order ref",
                "invoice",
                "invoice id",
                "invoice no",
                "invoice number",
                "transaction id",
            ),
        ),
        Field(
            "line_number",
            "Line number",
            "ref",
            help="Tells apart two lines of one order. Needed if an order can list a product twice.",
            also_called=(
                "line",
                "line id",
                "line no",
                "line item",
                "order line",
                "item no",
                "row id",
            ),
        ),
        Field(
            "product",
            "Product ID",
            "ref",
            help="Use the same ID as in your Products upload.",
            also_called=(
                "product",
                "sku",
                "item",
                "item id",
                "product code",
                "product ref",
                "stock code",
                "product name",
                "article",
            ),
        ),
        Field(
            "order_date",
            "Order date",
            "date",
            True,
            also_called=("date", "invoice date", "transaction date", "sale date", "sold on"),
        ),
        Field(
            "quantity",
            "Quantity",
            "quantity",
            True,
            help="Negative for a return.",
            also_called=("qty", "units", "units sold", "quantity ordered"),
        ),
        Field(
            "amount",
            "Line amount",
            "money",
            help="What the customer paid for the line, after discounts. Negative for a return.",
            also_called=(
                "amount",
                "sales",
                "total",
                "line total",
                "net amount",
                "revenue",
                "total amount",
                "net sales",
                "price paid",
            ),
        ),
        Field(
            "unit_price",
            "Unit price",
            "money",
            help="The price of one unit. Used when the file has no line amount.",
            also_called=(
                "price",
                "rate",
                "price per unit",
                "price each",
                "selling price",
                "sale price",
                "unit selling price",
            ),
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
                "canceled at",
                "canceled on",
                "cancelled on",
                "cancellation date",
                "cancelled date",
                "canceled date",
            ),
        ),
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            also_called=("customer", "customer no", "customer number", "client id", "account id"),
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="What the goods cost you. Unlocks profit.",
            also_called=("cost", "cost price", "unit cost price", "cogs", "purchase price"),
        ),
        Field(
            "discount",
            "Discount amount",
            "money",
            help="The discount on the line, as an amount or a percentage.",
            also_called=("discount", "discount value"),
        ),
        Field("region", "Region", "text", also_called=("area", "territory", "state", "country")),
        Field(
            "channel",
            "Channel",
            "text",
            also_called=("sales channel", "source", "store", "platform"),
        ),
        Field("campaign", "Campaign", "text", also_called=("campaign name", "promo", "promotion")),
    ),
)

CUSTOMERS = Dataset(
    key="customers",
    label="Customers",
    description="One row for each customer.",
    unlocks=("Customer details",),
    fields=(
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            True,
            also_called=("customer", "id", "client id", "account id", "customer number"),
        ),
        Field(
            "signup_date",
            "Sign-up date",
            "date",
            also_called=(
                "signup",
                "joined",
                "created",
                "created at",
                "registration date",
                "customer since",
            ),
        ),
        Field("region", "Region", "text", also_called=("area", "territory", "state", "country")),
        Field("segment", "Segment", "text", also_called=("type", "customer type", "tier", "group")),
    ),
)

PRODUCTS = Dataset(
    key="products",
    label="Products",
    description="One row for each product you sell.",
    unlocks=("Sales by category", "Profit (needs unit costs)"),
    fields=(
        Field(
            "product_id",
            "Product ID",
            "ref",
            True,
            also_called=("sku", "id", "item id", "product code", "stock code", "product"),
        ),
        Field(
            "name",
            "Name",
            "text",
            True,
            also_called=("product name", "title", "description", "item name"),
        ),
        Field(
            "category",
            "Category",
            "text",
            also_called=("product category", "department", "type", "group"),
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="Used for profit when a sales line has no cost of its own.",
            also_called=("cost", "cost price", "purchase price", "cogs"),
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
    fields=(
        Field(
            "customer_id",
            "Customer ID",
            "ref",
            True,
            also_called=("customer", "client id", "account id", "subscriber id"),
        ),
        Field(
            "start_date",
            "Start date",
            "date",
            True,
            allow_future=True,
            also_called=("start", "started", "subscribed on", "created at"),
        ),
        Field(
            "end_date",
            "End date",
            "date",
            allow_future=True,
            help="Leave empty while the subscription is active.",
            also_called=("end", "ended", "cancelled", "cancelled on", "canceled at", "churn date"),
        ),
        Field("plan", "Plan", "text", also_called=("plan name", "product", "tier")),
        Field(
            "price",
            "Price",
            "money",
            help="Per billing period.",
            also_called=("amount", "mrr", "monthly price", "fee"),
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
    fields=(
        Field("spend_date", "Date", "date", True, also_called=("day", "report date", "spend date")),
        Field("channel", "Channel", "text", True, also_called=("platform", "source", "network")),
        Field("spend", "Spend", "money", True, also_called=("cost", "amount spent", "ad spend")),
        Field("campaign", "Campaign", "text", also_called=("campaign name",)),
        Field("impressions", "Impressions", "count", also_called=("views",)),
        Field("clicks", "Clicks", "count", also_called=("link clicks",)),
        Field(
            "conversions", "Conversions", "count", also_called=("purchases", "orders", "results")
        ),
        Field(
            "attributed_revenue",
            "Attributed revenue",
            "money",
            help="Sales your ad platform credits to this spend. Needed for return on spend.",
            also_called=("revenue", "conversion value", "purchase value"),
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
    fields=(
        Field(
            "product",
            "Product ID",
            "ref",
            True,
            also_called=("product", "sku", "item", "product name"),
        ),
        Field(
            "body",
            "Review text",
            "body",
            True,
            also_called=("review", "text", "comment", "review body", "feedback", "content"),
        ),
        Field("rating", "Rating", "rating", also_called=("stars", "score")),
        Field(
            "review_date", "Date", "date", also_called=("review date", "created at", "posted on")
        ),
    ),
)

DATASETS: dict[str, Dataset] = {
    item.key: item for item in (SALES, CUSTOMERS, PRODUCTS, SUBSCRIPTIONS, MARKETING, REVIEWS)
}


def simplify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


_TOTALS = {"total", "total amount"}
_BESIDE_A_TOTAL = "shipping delivery freight tax taxes gst cgst sgst igst vat subtotal lineitem"


def total_of_an_order(header: str, headers: list[str]) -> bool:
    """A column called Total, in a file that lists shipping or tax beside it."""
    words = {word for name in headers for word in simplify(name).split()}
    return simplify(header) in _TOTALS and not words.isdisjoint(_BESIDE_A_TOTAL.split())


def suggest_mapping(dataset: Dataset, headers: list[str]) -> dict[str, str]:
    """A starting point the user confirms. Exact names only, each header once."""
    available = {
        simplify(header): header
        for header in reversed(headers)
        if dataset is not SALES or not total_of_an_order(header, headers)
    }
    mapping: dict[str, str] = {}
    used: set[str] = set()
    for names_of in (
        lambda item: (item.label, item.key),
        lambda item: item.also_called,
    ):
        for item in dataset.fields:
            if item.key in mapping:
                continue
            for name in names_of(item):
                header = available.get(simplify(name))
                if header and header not in used:
                    mapping[item.key] = header
                    used.add(header)
                    break
    return mapping


def mapping_problems(dataset: Dataset, headers: list[str], mapping: dict[str, str]) -> list[str]:
    problems = []
    known = {item.key for item in dataset.fields}
    for key, header in mapping.items():
        if key not in known:
            problems.append(f"{dataset.label} has no field called {key}.")
        elif header not in headers:
            problems.append(f"The file has no column called {header}.")
    for item in dataset.fields:
        if item.required and item.key not in mapping:
            problems.append(f"Choose the column for {item.label}.")
    for group in dataset.one_of:
        if not any(key in mapping for key in group):
            labels = " or ".join(dataset.field(key).label for key in group)
            problems.append(f"Choose the column for {labels}.")
    repeated = {header for header in mapping.values() if list(mapping.values()).count(header) > 1}
    problems.extend(f"The column {header} is used twice." for header in sorted(repeated))
    return problems
