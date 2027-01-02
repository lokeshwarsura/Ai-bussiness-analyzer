"""Files with one row for each order, against values worked out by hand.

WHOLE    INV-1  400, after a discount of 100     INV-2  300
         Revenue 700 from 2 orders, 350 each. Discount 100 / 800 = 0.125

LINES    A1  3 TEA for 300, cost 60 each         1 CUP for 200, cost 150
         Profit (300 - 180) + (200 - 150) = 170, margin 170 / 500 = 0.34

Both     Revenue 1200 from 3 orders, 400 each. The profit covers
         500 / 1200 = 0.416667 of it. TEA is 300 / 500 = 0.6 of what has products
"""

import uuid
from datetime import date
from decimal import Decimal

import pytest

from app.core.db import worker_session
from app.core.models import Organisation
from app.imports.datasets import SALES
from app.metrics import sales
from app.metrics.figure import Figure
from app.metrics.period import Period
from app.metrics.routes import Breakdown
from app.metrics.sales import SalesFilter
from app.reports import sections
from tests.helpers import check_body, sales_csv

WHOLE = (
    "Invoice No,Invoice Date,Customer ID,Channel,Invoice Amount,Discount\n"
    "INV-1,2026-01-05,C1,Shop,400,100\n"
    "INV-2,2026-01-06,C2,Web,300,\n"
)
HEADER = "Invoice No,Invoice Date,Invoice Amount"
LINE_HEADER = "Order ID,Line number,Product ID,Order date,Quantity,Line amount,Channel"
LINES = sales_csv(
    "A1,1,TEA,2026-01-07,3,300,Shop",
    "A1,2,CUP,2026-01-07,1,200,Shop",
    header=LINE_HEADER,
)
PRODUCTS = "Product ID,Name,Category,Unit cost\nTEA,Green tea,Drinks,60\nCUP,Cup,Kitchen,150\n"
BY_ORDER = {"answers": {"row_is": "order"}}
ALL = {"preset": "all"}
LEFT_OUT = {"reason": "Orders that were uploaded without products", "count": 2}
NOT_COMPARABLE = (
    "Some orders were uploaded without products, so the two periods are not comparable."
)
FEBRUARY = {"preset": "custom", "start": "2026-02-01", "end": "2026-02-28"}
NO_PRODUCTS = "These orders were uploaded without products. Upload sales with products to see this."


def one_row_each(*rows: str) -> str:
    return sales_csv(*rows, header=HEADER)


def metrics(person, company: str, path: str, **params):
    return person.get(f"/organisations/{company}/metrics/{path}", **ALL, **params)


def errors(person, company: str, upload: dict) -> list[str]:
    found = person.get(f"/organisations/{company}/uploads/{upload['id']}/errors")
    return [item["reason"] for item in found["items"]]


@pytest.fixture
def whole(asha, shop) -> str:
    asha.import_file(shop, "sales", WHOLE, **BY_ORDER)
    return shop


@pytest.fixture
def both(asha, whole) -> str:
    asha.import_file(whole, "products", PRODUCTS)
    asha.import_file(whole, "sales", LINES)
    return whole


# --- Importing them -----------------------------------------------------------


def test_each_row_is_one_order(asha, shop):
    upload = asha.upload(shop, None, WHOLE)
    assert upload["dataset"] == "sales"
    assert upload["mapping"]["amount"] == "Invoice Amount"
    checked = asha.check(shop, upload, **BY_ORDER)
    preview = {item["label"]: item["value"] for item in checked["preview"]}
    assert preview == {
        "Revenue": "700",
        "Discounts": "100",
        "Orders": "2",
        "First order": "2026-01-05",
        "Last order": "2026-01-06",
        "New rows": "2",
        "Replacing earlier rows": "0",
    }
    assert any("without products" in warning for warning in checked["warnings"])
    asha.commit(shop, checked)
    figures = asha.figures(shop)
    assert [figures[key]["value"] for key in ("revenue", "orders", "average_order_value")] == [
        *("700", "2", "350")
    ]


def test_the_questions_about_a_whole_order_do_not_speak_of_lines():
    for field in SALES.read_as("order").fields:
        assert "line" not in f"{field.label} {field.help}".lower()


def test_only_a_file_of_whole_orders_keeps_a_new_answer(asha, shop):
    """A version from before whole orders can then still open every other file."""
    lines = asha.upload(shop, "sales", LINES)
    asha.check(shop, lines, answers={"row_is": "line"})
    invoices = asha.upload(shop, "sales", WHOLE)
    asha.check(shop, invoices, **BY_ORDER)

    def answers(upload):
        return asha.get(f"/organisations/{shop}/uploads/{upload['id']}")["answers"]

    assert answers(lines)["row_is"] is None
    assert answers(invoices)["row_is"] == "order"


def test_the_person_must_say_that_a_row_is_an_order(asha, shop):
    upload = asha.upload(shop, "sales", WHOLE)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    refused = asha.send("POST", path, 422, json=check_body(upload))["detail"]
    assert "Quantity" in refused and "Product ID" in refused


def test_a_whole_order_has_no_product(asha, shop):
    upload = asha.upload(shop, "sales", LINES)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    refused = asha.send("POST", path, 422, json=check_body(upload, **BY_ORDER))["detail"]
    assert "one row for each order" in refused and "Product ID" in refused


def test_a_repeated_invoice_is_refused(asha, shop):
    rows = ("INV-1,2026-01-05,400", "INV-1,2026-01-05,150", "INV-2,2026-01-06,300")
    checked = asha.check(shop, asha.upload(shop, "sales", one_row_each(*rows)), **BY_ORDER)
    assert (checked["valid_count"], checked["rejected_count"]) == (1, 2)
    assert set(errors(asha, shop, checked)) == {
        "Order INV-1 is in more than one row, so a row is not a whole order here (rows 2, 3)"
    }


def test_the_same_order_again_replaces_it_and_undo_brings_it_back(asha, whole):
    again = asha.import_file(whole, "sales", one_row_each("INV-1,2026-01-05,450"), **BY_ORDER)
    assert asha.revenue(whole) == "750"
    asha.undo(whole, again)
    assert asha.revenue(whole) == "700"


def test_undoing_the_only_import_leaves_nothing(asha, shop):
    done = asha.import_file(shop, "sales", WHOLE, **BY_ORDER)
    asha.undo(shop, done)
    assert asha.revenue(shop) is None


BY_LINE = "INV-1,1,TEA,2026-01-05,1,400"
BY_PRODUCT = "INV-1,TEA,2026-01-05,1,400"
AS_LINES = [
    sales_csv(BY_LINE),
    sales_csv(BY_PRODUCT, header="Order ID,Product ID,Order date,Quantity,Line amount"),
]


@pytest.mark.parametrize("lines", AS_LINES, ids=["line numbers", "products"])
def test_an_order_is_never_stored_whole_and_by_line(asha, shop, lines):
    first = asha.import_file(shop, "sales", one_row_each("INV-1,2026-01-05,400"), **BY_ORDER)
    checked = asha.check(shop, asha.upload(shop, "sales", lines))
    assert checked["status"] == "failed"
    assert checked["failure"].startswith("Order INV-1 was imported as one whole order")
    asha.undo(shop, first)

    asha.import_file(shop, "sales", lines)
    upload = asha.upload(shop, "sales", one_row_each("INV-1,2026-01-05,400"))
    checked = asha.check(shop, upload, **BY_ORDER)
    assert checked["status"] == "failed"
    assert checked["failure"].startswith("Order INV-1 was imported line by line")
    assert asha.revenue(shop) == "400"


def test_statuses_and_credit_notes(asha, shop):
    """750 = 1000 - 250. A cancelled order may lack its amount."""
    content = sales_csv(
        *("1,2026-01-05,1000,Paid", "2,2026-01-06,-250,Paid", "3,2026-01-07,,Cancelled"),
        header=f"{HEADER},Status",
    )
    answers = {"row_is": "order", "statuses": {"Paid": True, "Cancelled": False}}
    checked = asha.check(shop, asha.upload(shop, "sales", content), answers=answers)
    preview = {item["label"]: item["value"] for item in checked["preview"]}
    assert preview["Orders with a negative amount"] == "1"
    assert preview["Orders that do not count"] == "1"
    asha.commit(shop, checked)
    assert asha.revenue(shop) == "750"
    assert asha.figures(shop)["orders"]["value"] == "2"


def test_an_order_that_counts_needs_its_amount(asha, shop):
    content = one_row_each("INV-1,2026-01-05,", "INV-2,2026-01-06,300")
    checked = asha.check(shop, asha.upload(shop, "sales", content), **BY_ORDER)
    assert errors(asha, shop, checked) == ["This is empty"]


def test_the_next_file_starts_from_the_same_answer(asha, whole):
    upload = asha.upload(whole, None, WHOLE.replace("INV-", "INV-9"))
    assert upload["answers"]["row_is"] == "order"
    assert asha.check(whole, upload, answers=upload["answers"])["status"] == "ready"


def test_a_total_beside_tax_is_left_to_the_person(asha, shop):
    content = "Invoice No,Invoice Date,Taxable value,GST,Total\nINV-1,2026-01-05,100,18,118\n"
    upload = asha.upload(shop, None, content)
    assert upload["dataset"] == "sales"
    assert "amount" not in upload["mapping"]
    assert upload["unclear"]["amount"] == ["Taxable value", "Total"]
    mapping = upload["mapping"] | {"amount": "Total"}
    checked = asha.check(shop, upload, mapping=mapping, **BY_ORDER)
    assert any("may include shipping or tax" in warning for warning in checked["warnings"])


# --- Figures ------------------------------------------------------------------


def test_figures_of_whole_orders(asha, whole):
    figures = asha.figures(whole)
    assert figures["revenue"]["provenance"]["record_name"] == "whole orders"
    assert figures["revenue"]["provenance"]["records_used"] == 2
    for key in ("gross_profit", "gross_margin"):
        assert figures[key]["value"] is None
        assert figures[key]["reason"] == NO_PRODUCTS
        assert figures[key]["needs_upload"] == "sales"


@pytest.mark.parametrize("dimension", ["product", "category"])
def test_nothing_is_said_about_products(asha, whole, dimension):
    found = metrics(asha, whole, f"breakdown/{dimension}")
    assert (found["groups"], found["total"]) == ([], 0)
    assert (found["reason"], found["needs_upload"]) == (NO_PRODUCTS, "sales")
    assert metrics(asha, whole, "filters")["category"] == []


def test_no_pairs_without_products(asha, whole):
    found = asha.get(f"/organisations/{whole}/analyses/pairs", **ALL)
    assert (found["reason"], found["needs_upload"]) == (NO_PRODUCTS, "sales")
    assert LEFT_OUT in found["provenance"]["excluded"]


def test_channels_have_revenue_but_no_quantity(asha, whole):
    shop, web = metrics(asha, whole, "breakdown/channel")["groups"]
    assert (shop["key"], shop["revenue"], shop["share"]) == ("Shop", "400", "0.571429")
    assert (web["key"], web["revenue"]) == ("Web", "300")
    assert shop["quantity"] is web["quantity"] is None


def test_the_list_and_the_page_of_an_order(asha, whole):
    listed = metrics(asha, whole, "orders", sort="largest")["orders"]
    assert [(item["order_id"], item["lines"], item["revenue"]) for item in listed] == [
        ("INV-1", None, "400"),
        ("INV-2", None, "300"),
    ]
    order = asha.get(f"/organisations/{whole}/metrics/order", order_id="INV-1")
    assert (order["revenue"], order["whole"]) == ("400", True)
    [row] = order["lines"]
    assert row["product"] is row["quantity"] is row["line_number"] is None
    assert (row["amount"], row["discount"], row["row_number"]) == ("400", "100", 2)


def test_what_needs_attention(asha, whole):
    items = {item["key"]: item for item in metrics(asha, whole, "attention")}
    assert "missing_cost" not in items
    assert items["whole_orders"]["title"] == "2 orders were uploaded without products"


def test_both_kinds_together(asha, both):
    figures = asha.figures(both)
    assert {key: figure["value"] for key, figure in figures.items()} == {
        "revenue": "1200",
        "orders": "3",
        "average_order_value": "400",
        "gross_profit": "170",
        "gross_margin": "0.34",
    }
    origin = figures["revenue"]["provenance"]
    assert (origin["record_name"], origin["records_used"]) == ("order lines and whole orders", 4)
    assert origin["excluded"] == []
    profit = figures["gross_profit"]
    assert profit["coverage"] == "0.416667"
    assert profit["provenance"]["excluded"] == [LEFT_OUT]
    assert (profit["provenance"]["records_used"], profit["provenance"]["record_name"]) == (
        *(2, "order lines"),
    )
    order = asha.get(f"/organisations/{both}/metrics/order", order_id="A1")
    assert order["whole"] is False


def test_products_leave_whole_orders_out_and_say_so(asha, both):
    found = metrics(asha, both, "breakdown/product")
    assert [(item["key"], item["revenue"], item["share"]) for item in found["groups"]] == [
        ("TEA", "300", "0.6"),
        ("CUP", "200", "0.4"),
    ]
    assert found["whole_orders"] == 2
    assert [item["name"] for item in metrics(asha, both, "breakdown/category")["groups"]] == [
        *("Drinks", "Kitchen")
    ]
    assert metrics(asha, both, "breakdown/channel")["whole_orders"] == 0


@pytest.mark.parametrize("only", [{"product": "TEA"}, {"category": "Drinks"}])
def test_one_product_says_what_it_cannot_know(asha, both, only):
    revenue = asha.figures(both, **only)["revenue"]
    assert (revenue["value"], revenue["provenance"]["excluded"]) == ("300", [LEFT_OUT])


def test_not_recorded_does_not_mean_whole_orders(asha, both):
    revenue = asha.figures(both, product="")["revenue"]
    assert revenue["value"] is None
    assert revenue["provenance"]["excluded"] == [LEFT_OUT]


def test_the_source_of_a_product_table_is_the_lines_in_it(asha, both):
    found = metrics(asha, both, "breakdown/product")
    origin = found["provenance"]
    assert (origin["records_used"], origin["record_name"]) == (2, "order lines")
    assert origin["excluded"] == [LEFT_OUT]
    whole, lines = asha.figures(both)["revenue"]["provenance"]["uploads"]
    assert origin["uploads"] == [lines] != [whole]
    revenue = Figure.model_validate(asha.figures(both)["revenue"])
    table = sections.breakdown(Breakdown.model_validate(found), "Performance", revenue)
    assert table.origin.records_used == 2
    # Where nothing is left out, it is the source of the revenue.
    channels = metrics(asha, both, "breakdown/channel")
    assert channels["provenance"] is None
    table = sections.breakdown(Breakdown.model_validate(channels), "Channels", revenue)
    assert table.origin.records_used == 4


@pytest.fixture
def february(asha, both) -> str:
    """TEA 1000 by line in February. The equal period before, 4 to 31 January, has
    300 of TEA by line, and 700 of which nobody knows the products."""
    more = ("B1,1,TEA,2026-01-01,1,50,Shop", "B2,1,TEA,2026-02-10,1,1000,Shop")
    asha.import_file(both, "sales", sales_csv(*more, header=LINE_HEADER))
    return both


def test_products_are_not_compared_with_orders_that_have_none(asha, february):
    def read(path, **more):
        return asha.get(f"/organisations/{february}/metrics/{path}", **FEBRUARY, **more)

    found = read("breakdown/product")
    assert [(item["key"], item["change"]) for item in found["groups"]] == [("TEA", None)]
    assert (found["whole_orders"], found["not_comparable"]) == (0, NOT_COMPARABLE)
    for only in ({"product": "TEA"}, {"category": "Drinks"}):
        for figure in read("summary", **only)["figures"]:
            assert figure["comparisons"][0]["change"] is None, figure["key"]
            assert figure["comparisons"][0]["reason"] == NOT_COMPARABLE
    # All sales can be compared, and so can channels: 1000 and 1200.
    assert read("summary")["figures"][0]["comparisons"][0]["change"] == "-0.166667"
    channels = read("breakdown/channel")
    assert (channels["groups"][0]["change"], channels["not_comparable"]) == ("0.111111", None)


def test_a_chart_of_one_product_says_what_it_leaves_out(asha, both):
    assert metrics(asha, both, "over-time", product="TEA")["whole_orders"] == 2
    assert metrics(asha, both, "over-time")["whole_orders"] == 0


def test_a_product_that_did_not_sell_is_not_a_missing_upload(asha, both):
    asha.import_file(both, "products", PRODUCTS + "MAT,Mat,Floor,10\n")
    found = metrics(asha, both, "breakdown/channel", product="MAT")
    assert (found["reason"], found["needs_upload"]) == ("There are no orders in this period.", None)
    # Nothing that was sold on the web has a product.
    found = metrics(asha, both, "breakdown/product", channel="Web")
    assert (found["reason"], found["needs_upload"]) == (NO_PRODUCTS, "sales")


def test_discounts_of_whole_orders_say_nothing_about_a_product(asha, both):
    """Only the invoice list has a discount column."""
    with worker_session(uuid.UUID(both)) as db:
        company = db.get(Organisation, uuid.UUID(both))
        year = Period(date(2026, 1, 1), date(2026, 12, 31))
        tea = sales.discount_rate(db, company, year, SalesFilter(product="TEA"))
        everything = sales.discount_rate(db, company, year, SalesFilter())
    assert (tea.value, tea.needs_upload) == (None, "sales")
    assert everything.value == Decimal("0.076923")


def test_a_channel_with_both_kinds_says_that_its_quantity_is_not_complete(asha, both):
    shop, web = metrics(asha, both, "breakdown/channel")["groups"]
    assert (shop["revenue"], shop["quantity"], shop["quantity_complete"]) == ("900", "4", False)
    assert (web["quantity"], web["quantity_complete"]) == (None, False)
    tea = metrics(asha, both, "breakdown/product")["groups"][0]
    assert (tea["quantity"], tea["quantity_complete"]) == ("3", True)


def test_the_discount_counts_whole_orders(asha, both, minimum):
    """TEA costs more than it brings, so its discount is compared with the usual one:
    150 / (1000 + 150) of all sales."""
    minimum(action_orders=1)
    asha.import_file(
        both,
        "sales",
        sales_csv(
            "A1,1,TEA,2026-01-07,3,100,Shop,50",
            header=f"{LINE_HEADER},Discount",
        ),
    )
    actions = asha.get(f"/organisations/{both}/actions", **ALL)["actions"]
    tea = next(item for item in actions if "Green tea" in item["title"])
    usual = next(item for item in tea["evidence"] if item["key"] == "discount_rate_all")
    assert usual["value"] == "0.130435"
    assert usual["provenance"]["records_used"] == 4


# --- The same in reports and answers ------------------------------------------


def test_reports_say_it_too(asha, both):
    found = metrics(asha, both, "breakdown/product")
    channels = metrics(asha, both, "breakdown/channel")
    revenue = asha.figures(both)["revenue"]
    table = sections.breakdown(
        Breakdown.model_validate(found), "Performance", Figure.model_validate(revenue)
    )
    assert table.notes == [
        "2 orders were uploaded without products. They are not in this table, and the shares are "
        "of the other sales."
    ]
    table = sections.breakdown(
        Breakdown.model_validate(channels), "Sales channels", Figure.model_validate(revenue)
    )
    assert "Quantities leave out orders that were uploaded without products." in table.notes
