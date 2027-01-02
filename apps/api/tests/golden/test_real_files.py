"""Files laid out like the exports of real systems, with answers worked out by hand.

Before phase 2A each of these was accepted and gave a wrong figure. The rows are
invented. The Shopify headings are the ones its help pages list; the others are
typical layouts.
"""

from pathlib import Path

import pytest

from tests.helpers import check_body

FILES = Path(__file__).parents[1] / "files"
SHOPIFY = {
    "order_id": "Name",
    "order_date": "Created at",
    "quantity": "Lineitem quantity",
    "product": "Lineitem sku",
    "unit_price": "Lineitem price",
    "status": "Financial Status",
    "cancelled_on": "Cancelled at",
    "currency": "Currency",
}


@pytest.fixture
def check(asha, shop):
    """Uploads one of the files and matches its columns."""

    def run(name: str, mapping: dict | None = None, **choices) -> dict:
        upload = asha.upload(shop, "sales", (FILES / name).read_bytes(), name)
        choices["mapping"] = upload["mapping"] | (mapping or {})
        return asha.check(shop, upload, **choices)

    return run


def asked(checked: dict) -> dict[str, dict]:
    assert checked["status"] == "needs_answer", checked["failure"]
    return {question["field"]: question for question in checked["questions"]}


def left_out(figure: dict) -> dict[str, int]:
    return {item["reason"]: item["count"] for item in figure["provenance"]["excluded"]}


NOT_COUNTED = "Order lines that do not count, because of their status or a cancellation"


def test_shopify_orders(asha, shop, check):
    """#1001 is 2 x 200 + 1 x 300 = 700, #1002 is 2 x 200 = 400, #1003 was cancelled."""
    checked = check("shopify_orders.csv", SHOPIFY)
    statuses = asked(checked)["statuses"]
    assert [item["label"] for item in statuses["items"]] == ["paid (2 orders)", "voided (1 order)"]
    checked = check(
        "shopify_orders.csv", SHOPIFY, answers={"statuses": {"paid": True, "voided": False}}
    )
    assert (checked["status"], checked["rejected_count"]) == ("ready", 0)
    asha.commit(shop, checked)
    figures = asha.figures(shop)
    assert figures["revenue"]["value"] == "1100"
    assert figures["orders"]["value"] == "2"
    assert figures["average_order_value"]["value"] == "550"
    assert left_out(figures["revenue"]) == {NOT_COUNTED: 1}


def test_the_total_of_a_shopify_order_is_not_a_line_amount(check):
    """ "Total" is 785 for the order, with shipping and tax, and only on its first row."""
    upload = check("shopify_orders.csv", {**SHOPIFY, "amount": "Total"})
    question = asked(upload)["amount_is"]
    assert "#1001" in question["prompt"]
    assert "785" in question["prompt"]
    answers = {"statuses": {"paid": True, "voided": False}, "amount_is": "order"}
    checked = check("shopify_orders.csv", {**SHOPIFY, "amount": "Total"}, answers=answers)
    assert checked["status"] == "failed"
    assert "Total is the amount of a whole order" in checked["failure"]


def test_the_total_is_not_suggested_next_to_shipping_and_tax(asha, shop):
    upload = asha.upload(shop, "sales", (FILES / "shopify_orders.csv").read_bytes())
    assert "amount" not in upload["mapping"]


def test_amazon_orders(asha, shop, check):
    """171-1 is 400 rupees, 171-2 was cancelled, 171-3 is 25 US dollars."""
    mapping = {
        "order_id": "amazon-order-id",
        "order_date": "purchase-date",
        "amount": "item-price",
        "region": "ship-state",
    }
    statuses = {"Shipped": True, "Cancelled": False}
    checked = check("amazon_orders.txt", mapping, answers={"statuses": statuses})
    money = [
        (item["label"], item["value"], item["currency"])
        for item in checked["preview"]
        if item["unit"] == "money"
    ]
    assert money == [("Revenue", "400", "INR"), ("Revenue in USD", "25", "USD")]
    asha.commit(shop, checked)
    # Both days: "all" ends on the 13th, the last day with a sale that counts.
    figures = asha.figures(shop, preset="custom", start="2026-05-13", end="2026-05-14")
    assert (figures["revenue"]["value"], figures["orders"]["value"]) == ("400", "1")
    assert left_out(figures["revenue"]) == {
        NOT_COUNTED: 1,
        "Order lines in a currency other than INR": 1,
    }


def test_two_currencies(asha, shop, check):
    asha.commit(shop, check("two_currencies.csv"))
    revenue = asha.figures(shop)["revenue"]
    assert revenue["value"] == "100"
    assert left_out(revenue) == {"Order lines in a currency other than INR": 1}


def test_cost_of_the_whole_line(asha, shop, check):
    """500 sold, 180 + 100 = 280 spent: a profit of 220. Read as unit costs, 740."""
    question = asked(check("cost_of_the_line.csv"))["cost_is"]
    assert question["prompt"] == "Order 1 has 3 units, and COGS says 180. What is that?"
    assert [option["label"] for option in question["options"]] == [
        "The cost of one unit, so 540 for the 3",
        "The cost of all 3 together",
    ]
    asha.commit(shop, check("cost_of_the_line.csv", answers={"cost_is": "line"}))
    figures = asha.figures(shop)
    assert figures["gross_profit"]["value"] == "220"
    assert figures["gross_margin"]["value"] == "0.44"
    line = asha.get(f"/organisations/{shop}/metrics/order", order_id="1")["lines"][0]
    assert (line["unit_cost"], line["total_cost"]) == (None, "180")


def test_discount_as_a_share(asha, shop, check):
    """800 after 20% off was 1,000. 900 after 10% off was 1,000. 300 of 2,000 is 15%."""
    question = asked(check("discount_as_a_share.csv"))["discount_is"]
    assert question["prompt"] == "Order CA-1 was sold for 800, and Discount says 0.2. What is that?"
    assert [option["label"] for option in question["options"]] == [
        "0.2 in money, so 800.2 before the discount",
        "A share: 20% off, so 1,000 before the discount",
    ]
    asha.commit(shop, check("discount_as_a_share.csv", answers={"discount_is": "share"}))
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="CA-1")
    assert (order["revenue"], order["lines"][0]["discount"]) == ("800", "200")
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="CA-2")
    assert (order["revenue"], order["lines"][0]["discount"]) == ("900", "100")


# --- After the import ---------------------------------------------------------

ORDERS = "Order ID,SKU,Date,Qty,Amount,Status,Region"


def test_an_order_that_is_cancelled_later(asha, shop):
    """The second export empties the amount of the cancelled order, as Amazon does."""
    asha.import_file(
        shop,
        "sales",
        f"{ORDERS}\n1,TEA,2026-05-13,1,100,Shipped,South\n2,CUP,2026-05-13,1,50,Shipped,South\n",
        answers={"statuses": {"Shipped": True}},
    )
    assert asha.revenue(shop) == "150"
    later = asha.import_file(
        shop,
        "sales",
        f"{ORDERS}\n2,CUP,2026-05-13,0,,Cancelled,South\n",
        answers={"statuses": {"Cancelled": False}},
    )
    figures = asha.figures(shop)
    assert (figures["revenue"]["value"], figures["orders"]["value"]) == ("100", "1")
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="2")
    assert order["revenue"] == "0"
    line = order["lines"][0]
    assert (line["amount"], line["status"], line["counts"]) == (None, "Cancelled", False)
    listed = asha.get(f"/organisations/{shop}/metrics/orders", preset="all")
    assert [item["order_id"] for item in listed["orders"]] == ["1"]
    asha.undo(shop, later)
    assert asha.revenue(shop) == "150"


def test_a_cancelled_order_with_a_line_that_was_skipped(asha, shop):
    """The date cancels the whole order, also a line that only an earlier file has."""
    header = "Order ID,SKU,Date,Qty,Amount"
    rows = "1,TEA,2026-05-13,1,100\n1,CUP,2026-05-13,1,40\n2,TEA,2026-05-13,1,10\n"
    asha.import_file(shop, "sales", f"{header}\n{rows}")
    csv = (
        f"{header},Cancelled at\n"
        "1,TEA,2026-05-13,1,100,2026-05-14\n1,CUP,2026-05-13,one,40,2026-05-14\n"
    )
    later = asha.import_file(shop, "sales", csv, skip_rejected=True)
    figures = asha.figures(shop)
    assert (figures["revenue"]["value"], figures["orders"]["value"]) == ("10", "1")
    assert left_out(figures["revenue"])[NOT_COUNTED] == 2
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="1")
    assert (order["revenue"], [line["counts"] for line in order["lines"]]) == ("0", [False, False])
    asha.undo(shop, later)
    assert asha.revenue(shop) == "150"


def test_a_file_in_which_nothing_counts(asha, shop):
    asha.import_file(
        shop,
        "sales",
        f"{ORDERS}\n1,TEA,2026-05-13,1,100,Void,South\n",
        answers={"statuses": {"Void": False}},
    )
    revenue = asha.figures(shop)["revenue"]
    assert revenue["value"] is None
    assert revenue["reason"]


def test_a_cost_of_the_line_wins_over_the_products_file(asha, shop):
    asha.import_file(shop, "products", "Product ID,Name,Unit cost\nTEA-1,Tea,1\nCUP-1,Cup,1\n")
    csv = (
        "Order ID,Date,SKU,Qty,Sales,COGS\n1,2026-05-13,TEA-1,3,300,180\n2,2026-05-13,CUP-1,2,9,\n"
    )
    asha.import_file(shop, "sales", csv, answers={"cost_is": "line"})
    # 300 - 180 = 120, and the cups cost 2 x 1 by the products file: 9 - 2 = 7.
    assert asha.figures(shop)["gross_profit"]["value"] == "127"
    line = asha.get(f"/organisations/{shop}/metrics/order", order_id="1")["lines"][0]
    assert (line["unit_cost"], line["total_cost"], line["cost_from"]) == (None, "180", None)


def test_files_with_and_without_tax(asha, shop):
    header = "Order ID,SKU,Date,Qty,Amount\n"

    def titles() -> list[str]:
        items = asha.get(f"/organisations/{shop}/metrics/attention", preset="all")
        return [item["title"] for item in items]

    title = "Some files include tax and others do not"
    asha.import_file(shop, "sales", f"{header}1,TEA,2026-05-13,1,118\n", tax="included")
    asha.import_file(shop, "sales", f"{header}2,TEA,2026-05-13,1,100\n", tax="unknown")
    assert title not in titles()
    asha.import_file(shop, "sales", f"{header}3,TEA,2026-05-13,1,100\n", tax="excluded")
    assert title in titles()
    uploads = asha.figures(shop)["revenue"]["provenance"]["uploads"]
    assert [item["tax"] for item in uploads] == ["included", "unknown", "excluded"]


def test_costs_without_tax_next_to_sales_with_it(asha, shop):
    asha.import_file(shop, "products", "SKU,Name,Cost\nTEA,Tea,50\n", tax="excluded")
    csv = "Order ID,SKU,Date,Qty,Amount\n1,TEA,2026-05-13,1,118\n"
    asha.import_file(shop, "sales", csv, tax="included")
    items = asha.get(f"/organisations/{shop}/metrics/attention", preset="all")
    assert "mixed_tax" in [item["key"] for item in items]


def test_warnings_before_the_import(asha, shop, check):
    """Refunds and discounts are zero in every row of this file, so they are not named."""
    left = {key: value for key, value in SHOPIFY.items() if key != "cancelled_on"}
    upload = asha.upload(shop, "sales", (FILES / "shopify_orders.csv").read_bytes())
    answers = {"statuses": {"paid": True, "voided": False}}
    checked = asha.check(shop, upload, mapping=left, answers=answers)
    assert checked["warnings"] == [
        "The column Cancelled at is not used. Cancelled orders would count as sales.",
        "The file has no line amounts, so each is worked out as quantity times unit price.",
    ]


def test_preview_totals(asha, shop):
    csv = (
        "Order ID,Date,SKU,Qty,Sales,COGS,Discount,Status\n"
        "1,2026-05-13,A,3,300,180,30,Paid\n"
        "2,2026-05-14,A,-1,-100,60,,Paid\n"
        "3,2026-05-15,A,1,100,60,,Void\n"
    )
    answers = {"cost_is": "line", "statuses": {"Paid": True, "Void": False}}
    checked = asha.check(shop, asha.upload(shop, "sales", csv), answers=answers)
    assert {item["label"]: item["value"] for item in checked["preview"]} == {
        "Revenue": "200",
        "Costs": "120",
        "Discounts": "30",
        "Orders": "2",
        "Order lines": "2",
        "Returned lines": "1",
        "Order lines that do not count": "1",
        "First order": "2026-05-13",
        "Last order": "2026-05-14",
        "New rows": "3",
        "Replacing earlier rows": "0",
    }


def test_answers_are_kept_and_go_with_the_sheet(asha, shop, check):
    checked = check("cost_of_the_line.csv", answers={"cost_is": "line"}, tax="included")
    assert checked["answers"]["cost_is"] == "line"
    assert checked["tax"] == "included"


def test_unknown_answers_are_refused(asha, shop):
    upload = asha.upload(shop, "sales", (FILES / "cost_of_the_line.csv").read_bytes())
    body = check_body(upload, answers={"cost_is": "maybe"})
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    assert asha.request("POST", path, json=body).status_code == 422
