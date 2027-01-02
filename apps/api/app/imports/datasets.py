"""The six kinds of upload: their columns, and what each one unlocks."""

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any, Literal, Self

from app.imports.columns import Cells, Columns, is_called
from app.imports.names import words
from app.imports.parsing import CellError, is_blank
from app.imports.values import (
    agree,
    multiply,
    nearly_all_fit,
    number_in,
    several_units,
    typed_value,
)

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
    # Whether any of these will do, so that the first one in the list is taken.
    any_will_do: bool = False
    # Names that systems use in two ways. Shown as possible, never suggested.
    unsure: tuple[str, ...] = ()
    allow_future: bool = False
    # A person may type one value for every row, such as the channel of the file.
    one_value: bool = False
    limit: int = 200
    # The version of this list that had it first. See FIELDS_OF.
    since: int = 1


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
    "also_called": ("area", "territory", "zone", "region name", "sales region", "customer region"),
    "or_else": (
        *("state", "province", "state name", "district", "city", "country"),
        *("location", "store location", "branch", "branch name"),
        *("customer state", "ship to state", "ship state", "shipping state", "delivery state"),
        *("place of supply", "customer billing state", "billing state"),
        *("default address province code", "default address province", "province code"),
        *("customer city", "ship to city", "ship city", "shipping city", "delivery city"),
        *("billing city", "city billing", "city shipping", "default address city"),
        *("customer country", "ship country", "shipping country", "billing country"),
    ),
    "any_will_do": True,
}
_KINDS_OF_CUSTOMER = (
    *("customer type", "customer segment", "customer group", "customer category"),
    *("customer class", "client type", "buyer type", "member type", "membership type"),
)

_LINES = Dataset(
    key="sales",
    label="Sales",
    description="One row for each line of an order, for each order, or for each sale.",
    unlocks=(
        "Overview",
        "Sales",
        "Products",
        "Sales Forecasting (needs enough past weeks)",
        "Customer Analytics and Segmentation (need customer IDs)",
    ),
    one_of=(("line_number", "product", "category"), ("amount", "unit_price")),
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
                "receipt id",
                "order reference",
                "sale id",
                "sales id",
                *("sub order number", "sub order id", "sales invoice number", "sale number"),
            ),
            or_else=("transaction id", "transaction number", "transaction"),
            unsure=("number",),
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
                *("sku code", "sku id", "sku number", "variant sku", "seller sku"),
                *("merchant sku", "item sku", "custom label", "article code", "part number"),
            ),
            or_else=(
                *("product", "item", "article", "service", "item purchased", "product purchased"),
                *("item sold", "product sold", "product service", "product service name"),
                *("product service full name", "menu item", "asin", "barcode"),
            ),
        ),
        Field(
            "product_name",
            "Product name",
            "text",
            help="Shown instead of the ID. A name in your Products upload wins.",
            also_called=(
                *("product title", "item name", "item title", "item description"),
                *("product description", "product detail", "product details", "service name"),
                *("description of goods", "goods description", "sku name"),
                "product title description",
            ),
            or_else=("item", "product", "menu item", "description", "title"),
            any_will_do=True,
            limit=500,
            since=2,
        ),
        Field(
            "category",
            "Category",
            "text",
            help="What kind of product it is. Your Products upload can give it too.",
            also_called=(
                *("product category", "item category", "category name", "categories"),
                *("product line", "product type", "item type", "product group", "item group"),
                *("department", "product family", "sales category", "product category name"),
            ),
            any_will_do=True,
            since=2,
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
                "date sold",
                "purchase date",
                "ordered on",
                "date ordered",
                "billing date",
                *("order placed at", "order placed on", "placed on", "order created at"),
                *("order created on", "order created date", "order creation date"),
            ),
            or_else=(
                *("date", "transaction date", "created at", "date purchase", "day"),
                *("created on", "created date", "posting date", "document date"),
            ),
        ),
        Field(
            "quantity",
            "Quantity",
            "quantity",
            True,
            help="Negative for a return. If every row is one unit, type 1 for all rows.",
            also_called=(
                "units",
                "units sold",
                "quantity ordered",
                "quantity sold",
                "order quantity",
                "billed quantity",
                "item quantity",
                "transaction quantity",
                "number of units",
                "number of units sold",
                "quantity refund",
                *("order item quantity", "sold quantity"),
            ),
            or_else=("units shipped", "boxes shipped", "boxes", "pieces", "pcs", "nos"),
            one_value=True,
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
                "sale amount",
                "price paid",
                *("net value", "order item total", "line value", "net sales amount"),
            ),
            or_else=(
                "total",
                "total amount",
                "total price",
                "revenue",
                *("net total", "gross total", "gross amount", "gross sales"),
                *("total revenue", "total sales", "sales value", "value", "purchase amount"),
                *("total sales amount", "taxable value", "taxable amount", "sale value"),
                *("total value", "extended price"),
            ),
            unsure=(
                *("item price", "item total", "price after discount", "final invoice amount"),
                *("sold for", "net price", "discounted price", "supplier discounted price"),
                *("invoice amount", "invoice value", "tax exclusive gross", "subtotal"),
            ),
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
                "sales price",
                "unit selling price",
                "unit rate",
                *("price unit", "item unit price"),
            ),
            or_else=("price", "rate"),
            unsure=("item price", "item cost", "sold for", "net price", "discounted price"),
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
            also_called=(
                *("status", "financial status", "payment status", "order state"),
                *("invoice status", "sale status", "transaction status"),
                *("order item status", "reason for credit entry"),
            ),
            or_else=("delivery status", "shipment status", "shipping status"),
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
                "cancelled",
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
                "customer reference",
                "customer reference id",
                "buyer id",
                "party code",
                *("customer unique id", "buyer username", "customer key", "party id"),
            ),
            or_else=("customer",),
            # Two people can share a name, and then they would count as one.
            unsure=(
                *("customer name", "client name", "client", "buyer name", "buyer"),
                *("party name", "party", "customer email"),
            ),
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="What the goods cost you. Unlocks profit.",
            also_called=("cost price", "unit cost price", "purchase price", "cost per unit"),
            or_else=("cost", "cogs", "cost of goods sold"),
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
                *("total discount", "item discount", "discount given"),
            ),
        ),
        Field("region", "Region", "text", one_value=True, **_PLACES),
        Field(
            "channel",
            "Channel",
            "text",
            also_called=("sales channel", "order source", "marketplace"),
            or_else=("source", "store", "platform", "store name", "outlet", "branch"),
            one_value=True,
        ),
        Field(
            "campaign",
            "Campaign",
            "text",
            also_called=("campaign name", "promo", "promotion"),
            one_value=True,
        ),
        Field(
            "salesperson",
            "Salesperson",
            "text",
            help="Who made the sale.",
            also_called=(
                *("sales person", "sales rep", "sales representative", "sales executive"),
                *("sales agent", "sales associate", "sold by", "seller", "rep"),
                *("representative", "cashier", "waiter", "served by", "account manager"),
                *("salesman", "salesman name", "salesperson name", "sales rep name", "server"),
                *("server name", "cashier name", "waiter name", "seller name", "billed by"),
            ),
            or_else=("employee", "employee name", "staff", "agent"),
            one_value=True,
            since=2,
        ),
        Field(
            "payment_method",
            "Payment method",
            "text",
            also_called=(
                *("payment", "payment mode", "payment type", "payment option"),
                *("payment method title", "mode of payment", "paid by", "tender", "tender type"),
                *("payment method code", "payment method name"),
            ),
            or_else=("method",),
            one_value=True,
            since=2,
        ),
        Field(
            "customer_type",
            "Customer type",
            "text",
            help="Such as new and returning, or retail and wholesale.",
            also_called=_KINDS_OF_CUSTOMER,
            or_else=("segment", "membership"),
            one_value=True,
            since=2,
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
            or_else=("created", "created at", "created on", "created date", "date created"),
        ),
        Field("region", "Region", "text", one_value=True, **_PLACES),
        Field(
            "segment",
            "Segment",
            "text",
            also_called=_KINDS_OF_CUSTOMER,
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
                *("sku code", "sku id", "sku number", "variant sku", "item sku"),
                *("article number", "article code", "part number"),
            ),
            or_else=("id", "product"),
        ),
        Field(
            "name",
            "Name",
            "text",
            True,
            also_called=("product name", "product title", "item name", "sku name", "title"),
            or_else=("description",),
            limit=500,
        ),
        Field(
            "category",
            "Category",
            "text",
            also_called=(
                *("product category", "item category", "categories", "category name"),
                "department",
            ),
            or_else=("product type", "type", "group"),
            any_will_do=True,
            one_value=True,
        ),
        Field(
            "unit_cost",
            "Unit cost",
            "money",
            help="Used for profit when a sales line has no cost of its own.",
            also_called=("cost price", "purchase price", "cost per item", "cost per unit"),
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
    unlocks=("Churn Prediction",),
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
                "ended at",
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
            also_called=("plan name", "subscription plan", "plan tier", "plan type"),
            or_else=("product", "tier"),
            one_value=True,
        ),
        Field(
            "price",
            "Price",
            "money",
            help="Per billing period.",
            also_called=("mrr", "mrr amount", "monthly price", "plan price", "monthly fee", "fee"),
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
        Field(
            "spend_date",
            "Date",
            "date",
            True,
            also_called=("day", "report date", "spend date", "reporting starts"),
            or_else=("start date",),
        ),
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
            also_called=("amount spent", "ad spend", "total spend", "total spent"),
            or_else=("cost",),
        ),
        Field("campaign", "Campaign", "text", also_called=("campaign name",), one_value=True),
        Field("impressions", "Impressions", "count", also_called=("views",)),
        Field("clicks", "Clicks", "count", also_called=("link clicks",)),
        Field(
            "conversions",
            "Conversions",
            "count",
            also_called=("conversion",),
            or_else=("purchases", "orders", "results"),
        ),
        Field(
            "attributed_revenue",
            "Attributed revenue",
            "money",
            help="Sales your ad platform credits to this spend. Needed for return on spend.",
            also_called=(
                *("conversion value", "purchase value", "total conversion value"),
                "purchases conversion value",
            ),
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
    unlocks=("Sentiment Analysis",),
    telling=("body",),
    fields=(
        Field(
            "product",
            "Product ID",
            "ref",
            True,
            also_called=("sku", "product code", "item id", "item code", "asin"),
            or_else=("product", "item", "product name"),
            one_value=True,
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
            "rating",
            "Rating",
            "rating",
            also_called=("stars", "star rating", "review rating", "overall rating", "review stars"),
            or_else=("score", "overall"),
        ),
        Field(
            "review_date",
            "Date",
            "date",
            also_called=("review date", "review time", "posted on", "review created"),
            or_else=("created at",),
        ),
    ),
)

# What only the line of an order has.
OF_A_LINE = (
    *("line_number", "product", "product_name", "category"),
    *("quantity", "unit_price", "unit_cost"),
)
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
        *("sales amount", "amount paid", "price paid", "revenue", "total revenue"),
        *("value", "sales value", "purchase amount", "net value", "bill subtotal"),
        *("order subtotal", "total value", "sale value"),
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
        one_of=(("product", "category"), *_LINES.one_of[1:]),
        fields=tuple(
            _of_a_sale(item)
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

# A file that was imported with an older list may have columns that can be used now.
FIELDS_OF = 2

DATASETS: dict[str, Dataset] = {
    item.key: item for item in (SALES, CUSTOMERS, PRODUCTS, SUBSCRIPTIONS, MARKETING, REVIEWS)
}


# --- Suggestions --------------------------------------------------------------

_TOTALS = ("total", "total amount", "total price", "total revenue", "total value")
_BESIDE_A_TOTAL = {
    *("shipping", "delivery", "freight", "tax", "taxes", "gst", "cgst", "sgst", "igst", "vat"),
    *("subtotal", "lineitem"),
}
_BEFORE_TAX = {"net", "subtotal", "sub", "taxable"}


def total_of_an_order(header: str, columns: Columns, *, by_order: bool = False) -> bool:
    """A column called Total, in a file that lists shipping or tax beside it. With
    one row for each order, that goes for every amount that is not called net."""
    if by_order:
        if not _BEFORE_TAX.isdisjoint(words(header)):
            return False
    elif not is_called(header, _TOTALS):
        return False
    return not _BESIDE_A_TOTAL.isdisjoint(columns.words)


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
# These only if the file still has them.
_ALSO_SHOPIFY = {
    "payment_method": "Payment Method",
    "channel": "Source",
    "salesperson": "Employee",
}


def _shopify(columns: Columns) -> dict[str, str]:
    more = {key: name for key, name in _ALSO_SHOPIFY.items() if name in columns.headers}
    mapping = _SHOPIFY | more
    if "Lineitem name" in columns.headers:
        named = "product_name" if all(columns.cells("Lineitem sku")) else "product"
        mapping[named] = "Lineitem name"  # many shops use no SKUs
    return mapping


# Which names are tried, and whether a heading may also be nearly that name. What a
# column is surely called comes before what it could be called.
_ROUNDS: tuple[tuple[Callable[[Field], tuple[str, ...]], bool], ...] = (
    (lambda item: (item.label,), False),
    (lambda item: (item.key,), False),
    (lambda item: item.also_called, False),
    (lambda item: (item.label, item.key, *item.also_called), True),
    (lambda item: item.or_else, False),
    (lambda item: item.or_else, True),
)


def suggest(dataset: Dataset, columns: Columns) -> Suggestion:
    """Matches names, and then looks whether the first rows can hold such values.
    Each column is used once."""
    if dataset is SALES and set(_SHOPIFY.values()) <= set(columns.headers):
        return Suggestion(_shopify(columns), {}, known=True)

    mapping: dict[str, str] = {}
    unclear: dict[str, list[str]] = {}

    def free(names: Sequence[str], kind: Kind, nearly: bool) -> list[str]:
        """The columns with one of these names that nothing else uses."""
        taken = set(mapping.values())
        found = columns.called(names, kind, nearly=nearly)
        return [header for header in found if header not in taken]

    def match(fields: Sequence[Field], *, empty: bool) -> None:
        for names_of, nearly in _ROUNDS:
            for item in fields:
                if item.key in mapping or item.key in unclear:
                    continue
                found = free(names_of(item), item.kind, nearly)
                found = [header for header in found if columns.is_empty(header) is empty]
                if item.key == "amount":
                    found = [name for name in found if not total_of_an_order(name, columns)]
                if len(found) == 1 or (found and item.any_will_do):
                    mapping[item.key] = found[0]
                elif found:
                    unclear[item.key] = sorted(found, key=columns.headers.index)

    match(dataset.fields, empty=False)
    if dataset is SALES:
        _name_products(mapping, unclear, columns)
        _settle_sums(mapping, unclear, columns)
    if dataset is SALES.by_order:
        # Several sums of one order, or one that can include tax: a person has to say.
        mapping.pop("amount", None)
        unclear.pop("amount", None)
        item = dataset.field("amount")
        names = (item.label, item.key, *item.also_called)
        found = {*free(names, item.kind, nearly=False), *free(names, item.kind, nearly=True)}
        if len(found) == 1 and not total_of_an_order(min(found), columns, by_order=True):
            mapping["amount"] = found.pop()
        elif found:
            unclear["amount"] = sorted(found, key=columns.headers.index)
    for item in dataset.fields:
        if item.key in mapping or item.key in unclear or not item.unsure:
            continue
        kind = item.kind if item.kind == "money" else "text"
        found = {*free(item.unsure, kind, nearly=False), *free(item.unsure, kind, nearly=True)}
        if found := {header for header in found if not columns.is_empty(header)}:
            unclear[item.key] = sorted(found, key=columns.headers.index)
    if dataset.key == SALES.key and "status" not in mapping and "status" not in unclear:
        kinds = [name for name in columns.headers if name not in mapping.values()]
        sums = [mapping.get(key) for key in ("amount", "quantity", "unit_price")]
        sums += unclear.get("amount", [])
        said = [name for name in kinds if _says_what_counts(name, columns, [*filter(None, sums)])]
        if said:
            mapping["status"] = said[0]
    # A column that nobody filled in is no order number, but it can be a discount that
    # nobody gave.
    needed = {key for group in dataset.one_of for key in group}
    rest = [item for item in dataset.fields if not item.required and item.key not in needed]
    match(rest, empty=True)
    return Suggestion(mapping, unclear)


# A column with one of these names can say that a row is no sale.
_KINDS_OF_ENTRY = (
    *("transaction type", "event type", "entry type", "voucher type", "document type"),
    *("sale type", "sales type", "order type", "invoice type", "type of transaction"),
    *("return status", "refund status", "cancellation status", "type", "transaction"),
)
_YES_OR_NO = (
    *("void", "voided", "cancelled", "returned", "refunded", "return", "refund"),
    *("is void", "is voided", "is cancelled", "is returned", "is refunded", "is return"),
)
_NO_SALE = re.compile(
    r"\b(return|refund|cancel|void|credit ?(note|memo)|charge ?back|revers(al|ed)|rto)", re.I
)
_YES = {"true", "yes", "y"}
# More than this and it is no kind of anything.
_MANY_KINDS = 30


def no_sale(header: str, cell: Any) -> bool:
    """Whether a cell says that its row was sent back or cancelled."""
    if is_blank(cell):
        return False
    text = str(cell).strip().lower()
    if is_called(header, _YES_OR_NO):
        yes = _YES | {"1"} if words(header)[:1] == ("is",) else _YES
        return text in yes or _NO_SALE.match(text) is not None
    return _NO_SALE.search(text) is not None


def says_kinds(header: str) -> bool:
    return is_called(header, (*_KINDS_OF_ENTRY, *_YES_OR_NO))


def _says_what_counts(header: str, columns: Columns, sums: list[str]) -> bool:
    """A return with a minus sign is taken off already, so nobody has to be asked."""
    if not says_kinds(header) or len(set(map(str, columns.cells(header)))) > _MANY_KINDS:
        return False
    return any(
        no_sale(header, cell) and not any((number_in(value) or 0) < 0 for value in values)
        for cell, *values in columns.rows_of(header, *sums)
    )


def _name_products(
    mapping: dict[str, str], unclear: dict[str, list[str]], columns: Columns
) -> None:
    """Without a code for it, the name of a product is what tells it from others. A
    column called Description is one only in a file that counts things: in a bank
    statement it is not."""
    code, given = mapping.get("product"), mapping.get("product_name")
    if code and given:
        # Rows without a code would be refused, and the name is there for all of them.
        lacking = any(map(is_blank, columns.cells(code)))
        if lacking and not any(map(is_blank, columns.cells(given))):
            mapping["product"] = mapping.pop("product_name")
    if code or "product" in unclear:
        return
    name = SALES.field("product_name")
    mapping.pop("product_name", None)
    if given and ("quantity" in mapping or is_called(given, (name.label, *name.also_called))):
        mapping["product"] = given


# Goods and services tax in India, and value added tax elsewhere, in percent.
_TAX_RATES = {
    *map(Decimal, (0, 1, 3, 5, 6, 7, 9, 10, 12, 15, 18, 19, 20, 21, 22, 23, 25, 27, 28, 40)),
    *map(Decimal, ("0.1", "0.25", "1.5", "7.5")),
}
_ABOUT_TAX = {"tax", "taxable", "gst", "cgst", "sgst", "igst", "vat", "cess"}


def _is_a_tax_rate(header: str, columns: Columns) -> bool:
    """ "Rate" is the price in a bill and the tax in a tax report."""
    if words(header) != ("rate",) or _ABOUT_TAX.isdisjoint(columns.words):
        return False
    rates = {number_in(cell) for cell in columns.cells(header)} - {None}
    return bool(rates) and rates <= _TAX_RATES


def _settle_sums(mapping: dict[str, str], unclear: dict[str, list[str]], columns: Columns) -> None:
    """Quantity times price says more about a column than its name. It shows which
    amount is that of the row, and that a "unit cost" is what the customer paid."""
    amount, price = SALES.field("amount"), SALES.field("unit_price")
    quantity = mapping.get("quantity")
    rows_of, in_file = columns.rows_of, columns.headers.index
    empty = {name for name in columns.headers if columns.is_empty(name)}

    def called(names: Sequence[str]) -> list[str]:
        others = {column for key, column in mapping.items() if key not in ("amount", "unit_price")}
        found = [*columns.called(names, "money"), *columns.called(names, "money", nearly=True)]
        return [name for name in dict.fromkeys(found) if name not in others | empty]

    names = (amount.label, amount.key, *amount.also_called, *amount.or_else)
    amounts = [name for name in called(names) if not total_of_an_order(name, columns)]
    amounts.sort(key=in_file)
    # With one unit in every row, the price of one and that of all are the same.
    proof = quantity is not None and several_units(columns.cells(quantity))
    if proof:
        amounts += [name for name in called(amount.unsure) if name not in amounts]
        candidates = [mapping.get("unit_price")] if "unit_price" in mapping else []
        if not candidates:
            candidates = [*called(price.unsure), mapping.get("unit_cost")]
        for one in filter(None, candidates):
            if any(multiply(rows_of(quantity, one, all_)) for all_ in amounts if all_ != one):
                mapping["unit_price"] = one
                unclear.pop("unit_price", None)
                if mapping.get("unit_cost") == one:
                    del mapping["unit_cost"]
                break
    rate = mapping.get("unit_price")
    if rate and _is_a_tax_rate(rate, columns):
        others = [name for name in amounts if name != rate]
        if not quantity or not any(multiply(rows_of(quantity, rate, name)) for name in others):
            del mapping["unit_price"]

    one, now = mapping.get("unit_price"), mapping.get("amount")
    right: list[str] = []
    before: list[str] = []
    if quantity and one:
        amounts = [name for name in amounts if name != one]
        off = mapping.get("discount")
        if off and any(_is_something(cell) for cell in columns.cells(off)):
            right = [name for name in amounts if _less_discount(rows_of(quantity, one, off, name))]
        before = [name for name in amounts if multiply(rows_of(quantity, one, name))]
        right = right or before
        cost = mapping.get("unit_cost")
        if proof and cost and multiply(rows_of(quantity, one, cost)):
            del mapping["unit_cost"]  # it is the amount before tax, and no cost
    if right and (now is None or now in right or not _after_discounts(now)):
        net = [name for name in right if _after_discounts(name)]
        best = now if now in right and (_after_discounts(now) or not net) else (net or right)[0]
        if now is None or now in right or now in before:
            mapping["amount"] = best
            unclear.pop("amount", None)
        else:
            del mapping["amount"]
            unclear["amount"] = sorted({now, *right}, key=in_file)
        return
    if now is None:
        return
    # Next to a price, a total can be for the line or with tax and shipping.
    if one and is_called(now, _TOTALS):
        unclear["amount"] = [mapping.pop("amount")]
    elif not _after_discounts(now):
        net = [name for name in amounts if name != now and "net" in words(name)]
        if net:
            del mapping["amount"]
            unclear["amount"] = sorted({now, *net}, key=in_file)


def _after_discounts(header: str) -> bool:
    """Whether the heading itself says that this is what was paid for the row."""
    return "net" in words(header) or is_called(header, ("line amount", "line total", "price paid"))


def _is_something(cell: Any) -> bool:
    return cell is not None and bool(str(cell).strip(" 0.,-%"))


def _less_discount(rows: list[tuple[Any, ...]]) -> bool:
    """Whether the last column is quantity times price less the discount, which can
    be given as an amount or as a share."""
    filled = [(*cells[:2], cells[2] if _is_something(cells[2]) else 0, cells[3]) for cells in rows]
    return agree(filled, lambda many, one, off: many * one - off) or agree(
        filled, lambda many, one, off: many * one * (1 - off)
    )


def suggest_mapping(dataset: Dataset, headers: list[str]) -> dict[str, str]:
    return suggest(dataset, Columns(headers)).mapping


# Names of numbers that are no money.
_NO_MONEY = {
    *("id", "number", "code", "phone", "mobile", "zip", "pin", "pincode", "postcode", "year"),
    *("quantity", "units", "percent", "rate", "age", "latitude", "longitude"),
}
# With more columns than this, a list of them is no help.
_A_FEW = 4


def could_be(dataset: Dataset, columns: Columns, found: Suggestion) -> dict[str, list[str]]:
    """Columns with a name that the app does not know, for what is still missing. Their
    cells show what they can hold, and the person says whether they do."""
    known = {*found.mapping, *found.unclear}
    used = {*found.mapping.values(), *(name for names in found.unclear.values() for name in names)}
    rest = [name for name in columns.headers if name not in used and not columns.is_empty(name)]
    more: dict[str, list[str]] = {}
    for item in dataset.fields if columns.rows else ():
        group = next((keys for keys in dataset.one_of if item.key in keys), (item.key,))
        needed = item.required or len(group) > 1
        if item.kind not in ("date", "money") or not needed or not known.isdisjoint(group):
            continue
        names = [name for name in rest if nearly_all_fit(item.kind, columns.cells(name))]
        if item.kind == "money":
            names = [name for name in names if _NO_MONEY.isdisjoint(words(name))]
        if 0 < len(names) <= _A_FEW:
            more[item.key] = names
            known.add(item.key)
    return more


def new_fields(
    dataset: Dataset, headers: list[str], rows: Cells, mapping: dict[str, str], fields_of: int
) -> dict[str, str]:
    """Columns of an earlier import that the app had no use for then. What a person
    left out on purpose is not among them."""
    found = suggest(dataset, Columns(headers, rows)).mapping
    return {
        item.key: found[item.key]
        for item in dataset.fields
        if item.since > fields_of
        and item.key in found
        and item.key not in mapping
        and found[item.key] not in mapping.values()
    }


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
    for key, value in fixed.items():
        if key not in typed:
            label = labels_of_all.get(key, key)
            problems.append(f"{label} cannot be one value for the whole file.")
            continue
        label = dataset.field(key).label
        if key in mapping:
            problems.append(f"{label} has a column and a value for the whole file. Choose one.")
        try:
            typed_value(dataset.field(key).kind, value)
        except CellError as problem:
            problems.append(f"{label}: {problem}.")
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
