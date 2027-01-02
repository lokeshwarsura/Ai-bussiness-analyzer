"""Files with one row for each sale and no order numbers, worked out by hand.

2001  5 Jan   5 for 500, cost 60 each     profit 500 - 300 = 200
2001  5 Jan   the same again, a second sale        200
2002  6 Jan   1 for 200, cost 150                   50

Revenue 1200 from 3 orders, 400 each. Profit 450, margin 450 / 1200 = 0.375
"""

import pytest

from app.imports.datasets import SALES
from tests.helpers import check_body, sales_csv

HEADER = (
    "Product_ID,Sale_Date,Sales_Rep,Region,Sales_Amount,Quantity_Sold,Unit_Cost,Unit_Price,"
    "Sales_Channel"
)
FIRST = "2001,2026-01-05,Mira,North,500,5,60,100,Online"
THIRD = "2002,2026-01-06,Ann,South,200,1,150,200,Retail"
FOURTH = "2002,2026-01-09,Ann,South,300,2,150,150,Retail"
NUMBERED = "Order ID,Product ID,Order date,Quantity,Line amount\nA1,2001,2026-01-05,5,500\n"
SINGLE = {"answers": {"row_is": "sale"}}


def sales(*rows: str) -> str:
    return sales_csv(*rows, header=HEADER)


FILE = sales(FIRST, FIRST, THIRD)


def preview(checked: dict) -> dict[str, str]:
    return {item["label"]: item["value"] for item in checked["preview"]}


def orders(person, company: str) -> list[dict]:
    return person.get(f"/organisations/{company}/metrics/orders", preset="all")["orders"]


@pytest.fixture
def single(asha, shop) -> str:
    asha.import_file(shop, "sales", FILE, **SINGLE)
    return shop


def test_each_row_counts_as_one_order(asha, shop):
    upload = asha.upload(shop, None, FILE)
    assert upload["dataset"] == "sales"
    assert upload["mapping"] == {
        "product": "Product_ID",
        "order_date": "Sale_Date",
        "quantity": "Quantity_Sold",
        "amount": "Sales_Amount",
        "unit_price": "Unit_Price",
        "unit_cost": "Unit_Cost",
        "region": "Region",
        "channel": "Sales_Channel",
        "salesperson": "Sales_Rep",
    }
    checked = asha.check(shop, upload, **SINGLE)
    assert checked["rejected_count"] == 0
    assert preview(checked) == {
        "Revenue": "1200",
        "Costs": "750",
        "Orders": "3",
        "Order lines": "3",
        "Returned lines": "0",
        "First order": "2026-01-05",
        "Last order": "2026-01-06",
        "New rows": "3",
        "Replacing earlier rows": "0",
    }
    [warning] = checked["warnings"]
    assert "no order numbers" in warning and "each row counts as one order" in warning
    asha.commit(shop, checked)
    figures = asha.figures(shop)
    assert {key: figures[key]["value"] for key in ("revenue", "orders", "gross_profit")} == {
        **{"revenue": "1200", "orders": "3", "gross_profit": "450"}
    }
    assert figures["average_order_value"]["value"] == "400"
    assert figures["gross_margin"]["value"] == "0.375"


def test_the_list_of_orders_says_that_there_is_no_number(asha, single):
    found = orders(asha, single)
    assert len({order["order_id"] for order in found}) == 3
    assert all(order["order_id"].startswith("without number ") for order in found)
    detail = asha.get(f"/organisations/{single}/metrics/order", order_id=found[0]["order_id"])
    assert detail["order_date"] == "2026-01-06"
    assert [line["row_number"] for line in detail["lines"]] == [4]


def test_the_same_file_again_changes_nothing(asha, single):
    checked = asha.check(single, asha.upload(single, "sales", FILE), **SINGLE)
    assert preview(checked)["New rows"] == "0"
    assert any("3 of these sales are already stored" in text for text in checked["warnings"])
    asha.commit(single, checked)
    assert asha.revenue(single) == "1200"
    assert len(orders(asha, single)) == 3


def test_a_longer_export_adds_only_what_is_new(asha, single):
    longer = sales(FIRST, FIRST, THIRD, FOURTH)
    again = asha.import_file(single, "sales", longer, **SINGLE)
    assert asha.revenue(single) == "1500"
    asha.undo(single, again)
    assert asha.revenue(single) == "1200"


def test_a_corrected_file_warns_that_sales_can_count_twice(asha, single):
    corrected = sales(FIRST, FIRST, THIRD.replace(",200,1", ",210,1"))
    checked = asha.check(single, asha.upload(single, "sales", corrected), **SINGLE)
    [_, same, twice] = checked["warnings"]
    assert "2 of these sales are already stored" in same
    assert twice.startswith("1 other sale from 5 Jan 2026 to 6 Jan 2026 is already stored")
    assert "count twice" in twice and "Undo the earlier import" in twice


def test_numbered_orders_of_the_same_days_warn_too(asha, single):
    checked = asha.check(single, asha.upload(single, "sales", NUMBERED))
    [warning] = checked["warnings"]
    assert warning.startswith("2 sales without order numbers from 5 Jan 2026 are already stored")


def test_the_same_days_after_an_undo_do_not_warn(asha, shop):
    asha.undo(shop, asha.import_file(shop, "sales", FILE, **SINGLE))
    checked = asha.check(shop, asha.upload(shop, "sales", FILE), **SINGLE)
    assert len(checked["warnings"]) == 1


def test_a_file_without_numbers_says_what_to_answer(asha, shop):
    """What a person saw who chose the product as the order number."""
    upload = asha.upload(shop, "sales", FILE)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    mapping = {**upload["mapping"], "order_id": "Product_ID"}
    twice = asha.send("POST", path, 422, json=check_body(upload, mapping=mapping))["detail"]
    missing = asha.send("POST", path, 422, json=check_body(upload))["detail"]
    for refused in (twice, missing):
        assert "One sale, no order number" in refused


def test_a_single_sale_has_no_order_number(asha, shop):
    upload = asha.upload(shop, "sales", NUMBERED)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    refused = asha.send("POST", path, 422, json=check_body(upload, **SINGLE))["detail"]
    assert "Order ID" in refused and "without order numbers" in refused


def test_what_was_sold_is_needed():
    single = SALES.read_as("sale")
    fields = {field.key: field.required for field in single.fields}
    assert fields["quantity"] and fields["order_date"]
    assert ("product", "category") in single.one_of
    assert not {"order_id", "line_number"} & fields.keys()


def test_the_columns_of_a_single_sale_do_not_speak_of_lines():
    fields = SALES.read_as("sale").fields
    assert next(field.label for field in fields if field.key == "amount") == "Sale amount"
    for field in fields:
        assert "line" not in f"{field.label} {field.help}".lower()
