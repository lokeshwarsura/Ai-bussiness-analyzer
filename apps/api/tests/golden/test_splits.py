"""Where the revenue came from, worked out by hand from these rows.

T1  Masala chai  Drinks  5 Jan   Mira  North  Online  New        Cash   5 for  500, cost 60 each   200
T1  Masala chai  Gifts   6 Jan   Mira  South  Online  Returning  Card   2 for  300, cost 60 each   180
C1  Cup          Goods  10 Feb   Arun  North  Retail  New        Cash   1 for  200, cost 150        50
C2  Bowl         Goods  11 Feb         South  Retail             UPI    4 for 1000, cost 100 each  600

Revenue 2000 from 4 sales. Goods 1200 (0.6), Drinks 500 (0.25), Gifts 300 (0.15).
Mira 800 (0.4), Arun 200 (0.1), nobody named 1000 (0.5).
"""  # noqa: E501

import pytest

from tests.helpers import check_body, sales_csv

HEADER = (
    "Product_ID,Product_Name,Product_Category,Sale_Date,Sales_Rep,Region,Sales_Amount,"
    "Quantity_Sold,Unit_Cost,Customer_Type,Payment_Method,Sales_Channel"
)
FILE = sales_csv(
    "T1,Masala chai,Drinks,2026-01-05,Mira,North,500,5,60,New,Cash,Online",
    "T1,Masala chai,Gifts,2026-01-06,Mira,South,300,2,60,Returning,Card,Online",
    "C1,Cup,Goods,2026-02-10,Arun,North,200,1,150,New,Cash,Retail",
    "C2,Bowl,Goods,2026-02-11,,South,1000,4,100,,UPI,Retail",
    header=HEADER,
)
SINGLE = {"answers": {"row_is": "sale"}}


@pytest.fixture
def sold(asha, shop) -> str:
    asha.import_file(shop, None, FILE, **SINGLE)
    return shop


def splits(person, company: str, **params) -> dict[str, dict]:
    params.setdefault("preset", "all")
    found = person.get(f"/organisations/{company}/metrics/splits", **params)
    return {item["dimension"]: item for item in found["splits"]} | {
        "not_recorded": found["not_recorded"]
    }


def groups(split: dict) -> list[tuple]:
    return [(item["key"], item["revenue"], item["share"]) for item in split["groups"]]


def breakdown(person, company: str, dimension: str, **params) -> dict:
    params.setdefault("preset", "all")
    return person.get(f"/organisations/{company}/metrics/breakdown/{dimension}", **params)


# --- The new columns ----------------------------------------------------------


@pytest.mark.parametrize(
    ("dimension", "expected"),
    [
        ("category", {"Goods": "1200", "Drinks": "500", "Gifts": "300"}),
        ("salesperson", {None: "1000", "Mira": "800", "Arun": "200"}),
        ("payment_method", {"UPI": "1000", "Cash": "700", "Card": "300"}),
        ("customer_type", {None: "1000", "New": "700", "Returning": "300"}),
    ],
)
def test_revenue_by_each_new_column(asha, sold, dimension, expected):
    found = breakdown(asha, sold, dimension)
    assert {group["key"]: group["revenue"] for group in found["groups"]} == expected


@pytest.mark.parametrize(
    ("only", "revenue", "profit"),
    [
        ({"category": "Goods"}, "1200", "650"),
        ({"salesperson": "Mira"}, "800", "380"),
        ({"payment_method": "Cash"}, "700", "250"),
        ({"customer_type": ""}, "1000", "600"),
        ({"category": "Goods", "salesperson": "Arun"}, "200", "50"),
    ],
)
def test_every_figure_can_be_limited_to_them(asha, sold, only, revenue, profit):
    figures = asha.figures(sold, **only)
    assert (figures["revenue"]["value"], figures["gross_profit"]["value"]) == (revenue, profit)


def test_the_filters_list_them(asha, sold):
    found = asha.get(f"/organisations/{sold}/metrics/filters", preset="all")
    assert found["category"] == ["Drinks", "Gifts", "Goods"]
    assert found["salesperson"] == ["Arun", "Mira", None]
    assert found["payment_method"] == ["Card", "Cash", "UPI"]
    assert found["customer_type"] == ["New", "Returning", None]


def test_a_product_shows_the_name_from_the_sales_file(asha, sold):
    found = breakdown(asha, sold, "product")["groups"]
    assert [(group["key"], group["name"]) for group in found] == [
        ("C2", "Bowl"),
        ("T1", "Masala chai"),
        ("C1", "Cup"),
    ]


def test_an_order_shows_them(asha, sold):
    listed = asha.get(f"/organisations/{sold}/metrics/orders", preset="all", sort="largest")
    order_id = listed["orders"][1]["order_id"]
    order = asha.get(f"/organisations/{sold}/metrics/order", order_id=order_id)
    assert (order["salesperson"], order["payment_method"], order["customer_type"]) == (
        *(["Mira"], ["Cash"], ["New"]),
    )
    [line] = order["lines"]
    assert (line["product_name"], line["category"]) == ("Masala chai", "Drinks")


def test_the_products_file_names_a_product_and_the_sales_file_its_category(asha, sold):
    """One product can be sold in two categories, and only the sale knows in which."""
    rows = "Product ID,Name,Category\nT1,Chai blend,Tea\nC1,Cup,Tea\n"
    asha.import_file(sold, "products", rows)
    names = {item["key"]: item["name"] for item in breakdown(asha, sold, "product")["groups"]}
    assert names == {"C2": "Bowl", "T1": "Chai blend", "C1": "Cup"}
    kinds = {item["key"] for item in breakdown(asha, sold, "category")["groups"]}
    assert kinds == {"Drinks", "Gifts", "Goods"}
    sources = asha.figures(sold, category="Goods")["revenue"]["provenance"]["uploads"]
    assert len(sources) == 1


def test_the_category_comes_from_the_products_file_where_the_sale_has_none(asha, shop):
    asha.import_file(shop, "products", "Product ID,Name,Category\nA,Chai,Tea\n", "products.csv")
    asha.import_file(shop, "sales", sales_csv("1,1,A,2026-05-13,1,100"), "sales.csv")
    assert groups(splits(asha, shop)["category"]) == [("Tea", "100", "1")]
    sources = asha.figures(shop, category="Tea")["revenue"]["provenance"]["uploads"]
    assert {source["filename"] for source in sources} == {"sales.csv", "products.csv"}


def test_what_only_the_first_row_of_an_order_says_counts_for_all_of_it(asha, shop):
    header = "Order ID,SKU,Order date,Quantity,Line amount,Payment method,Salesperson"
    rows = ["A1,T1,2026-01-05,1,100,UPI,Mira", "A1,C1,2026-01-05,1,300,,"]
    asha.import_file(shop, None, sales_csv(*rows, header=header))
    assert groups(splits(asha, shop)["payment_method"]) == [("UPI", "400", "1")]


def test_two_salespeople_can_share_an_order(asha, shop):
    """Both are right, so the order is not refused."""
    header = "Order ID,SKU,Order date,Quantity,Line amount,Salesperson"
    rows = ["A1,T1,2026-01-05,1,100,Mira", "A1,C1,2026-01-05,1,300,Arun"]
    done = asha.import_file(shop, None, sales_csv(*rows, header=header))
    assert done["rejected_count"] == 0
    assert groups(splits(asha, shop)["salesperson"]) == [
        ("Arun", "300", "0.75"),
        ("Mira", "100", "0.25"),
    ]
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="A1")
    assert order["salesperson"] == ["Arun", "Mira"]


def test_a_file_with_categories_and_no_products(asha, shop):
    header = "Order ID,Date,Product Category,Quantity,Total Amount"
    rows = ["1,2026-01-05,Beauty,3,150", "1,2026-01-05,Clothing,2,1000", "2,2026-01-06,Beauty,1,50"]
    done = asha.import_file(shop, None, sales_csv(*rows, header=header))
    assert (done["valid_count"], done["rejected_count"]) == (3, 0)
    figures = asha.figures(shop)
    assert (figures["revenue"]["value"], figures["orders"]["value"]) == ("1200", "2")
    assert groups(splits(asha, shop)["category"])[0][:2] == ("Clothing", "1000")
    assert breakdown(asha, shop, "product")["reason"] == "Your sales files have no product column."


def test_single_sales_with_categories_and_no_products(asha, shop):
    header = "Sale Date,Category,Quantity,Sales Amount"
    rows = ["2026-01-05,Beauty,1,150", "2026-01-05,Clothing,1,150"]
    for _ in range(2):  # the same file again changes nothing
        asha.import_file(shop, None, sales_csv(*rows, header=header), **SINGLE)
    assert asha.revenue(shop) == "300"


def test_an_older_import_of_the_same_sales_is_replaced(asha, shop, owner_sql):
    """The new columns may not turn a sale into another one, or it would count twice."""
    upload = asha.upload(shop, None, FILE)
    later = {"product_name", "category", "salesperson", "customer_type", "payment_method"}
    mapping = {key: name for key, name in upload["mapping"].items() if key not in later}
    asha.commit(shop, asha.check(shop, upload, mapping=mapping, **SINGLE))
    asha.import_file(shop, None, FILE, mapping=upload["mapping"], **SINGLE)
    assert asha.revenue(shop) == "2000"
    assert asha.figures(shop, salesperson="Mira")["revenue"]["value"] == "800"


# --- All lists in one answer --------------------------------------------------


def test_every_list_adds_up_to_the_revenue(asha, sold):
    found = splits(asha, sold, limit=2)
    assert groups(found["category"]) == [("Goods", "1200", "0.6"), ("Drinks", "500", "0.25")]
    assert found["category"]["others"] == {"groups": 1, "revenue": "300", "share": "0.15"}
    assert groups(found["salesperson"]) == [(None, "1000", "0.5"), ("Mira", "800", "0.4")]
    assert [item["orders"] for item in found["category"]["groups"]] == [2, 1]
    assert found["region"]["others"] is None
    for dimension in ("category", "region", "channel", "salesperson", "payment_method"):
        split = found[dimension]
        rows = [*split["groups"], *filter(None, [split["others"]])]
        assert sum(int(row["revenue"]) for row in rows) == int(split["total"]) == 2000


def test_what_no_file_has_is_named(asha, sold):
    found = splits(asha, sold)
    assert found["not_recorded"] == ["campaign"]
    assert "campaign" not in found


def test_a_choice_limits_the_other_lists_and_not_its_own(asha, sold):
    found = splits(asha, sold, category="Gifts", limit=1)
    # Its own list keeps the others to compare with, and always shows the choice.
    assert groups(found["category"]) == [("Goods", "1200", "0.6"), ("Gifts", "300", "0.15")]
    assert found["category"]["others"] == {"groups": 1, "revenue": "500", "share": "0.25"}
    assert found["category"]["total"] == "2000"
    assert groups(found["region"]) == [("South", "300", "1")]
    assert found["region"]["total"] == "300"


def test_two_choices_limit_each_other(asha, sold):
    found = splits(asha, sold, category="Goods", region="North")
    assert groups(found["category"]) == [
        ("Drinks", "500", "0.714286"),
        ("Goods", "200", "0.285714"),
    ]
    assert groups(found["region"]) == [
        ("South", "1000", "0.833333"),
        ("North", "200", "0.166667"),
    ]
    assert groups(found["channel"]) == [("Retail", "200", "1")]


def test_a_choice_of_what_is_not_recorded(asha, sold):
    found = splits(asha, sold, salesperson="", limit=1)
    assert groups(found["salesperson"]) == [(None, "1000", "0.5")]
    assert found["region"]["total"] == "1000"


def test_orders_without_products_have_a_line_of_their_own(asha, sold):
    """They have no category, and that is not the same as one that is missing."""
    whole = "Order No,Order Date,Order Total\nW1,2026-02-12,500\n"
    asha.import_file(sold, None, whole, answers={"row_is": "order"})
    found = splits(asha, sold)["category"]
    assert found["without_products"] == {"orders": 1, "revenue": "500", "share": "0.2"}
    assert (found["total"], found["groups"][0]["share"]) == ("2500", "0.48")
    assert [group["key"] for group in found["groups"]] == ["Goods", "Drinks", "Gifts"]
    assert splits(asha, sold)["region"]["without_products"] is None


def test_returns_alone_have_no_shares(asha, shop):
    asha.import_file(
        shop, None, sales_csv("1,1,A,2026-05-13,-1,-100,Goa", header=f"{_LINES},Region")
    )
    [group] = splits(asha, shop)["region"]["groups"]
    assert (group["revenue"], group["share"]) == ("-100", None)


_LINES = "Order ID,Line number,Product ID,Order date,Quantity,Line amount"


def test_a_company_without_sales_has_no_lists(asha, shop):
    found = asha.get(f"/organisations/{shop}/metrics/splits")
    assert (found["splits"], found["not_recorded"]) == ([], [])


# --- A quantity that is typed --------------------------------------------------

NO_QUANTITY = "Date,Customer,Product,Amount\n2026-01-05,Ann,Bag,400\n2026-01-06,Ben,Bag,-100\n"


def test_each_row_can_be_one_unit(asha, shop):
    upload = asha.upload(shop, None, NO_QUANTITY)
    assert upload["dataset"] == "sales"
    asha.import_file(shop, None, NO_QUANTITY, fixed_values={"quantity": "1"}, **SINGLE)
    [bag] = breakdown(asha, shop, "product")["groups"]
    # One was sold and one came back.
    assert (bag["revenue"], bag["quantity"]) == ("300", "0")


@pytest.mark.parametrize("typed", ["0", "-1", "one"])
def test_a_typed_quantity_is_a_number(asha, shop, typed):
    upload = asha.upload(shop, None, NO_QUANTITY)
    body = check_body(upload, fixed_values={"quantity": typed}, **SINGLE)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    assert "Quantity: " in asha.send("POST", path, 422, json=body)["detail"]


# --- Costs that do not fit ----------------------------------------------------

ODD_COSTS = sales_csv(
    "T1,2026-01-05,500,5,600",
    "T1,2026-01-06,300,2,600",
    "C1,2026-02-10,200,1,50",
    header="Product_ID,Sale_Date,Sales_Amount,Quantity_Sold,Unit_Cost",
)


def test_costs_above_most_amounts_are_a_question(asha, shop):
    """The heading says unit cost, and then two of three sales would lose money."""
    checked = asha.check(shop, asha.upload(shop, None, ODD_COSTS), **SINGLE)
    [question] = checked["questions"]
    assert question["field"] == "cost_is"
    assert question["prompt"] == (
        "In 2 of 3 rows, the goods would have cost more than they were sold for. The sale of T1 on "
        "5 Jan 2026 has 5 units for 500, and Unit_Cost says 600. What is that?"
    )
    assert [(item["value"], item["label"]) for item in question["options"]] == [
        ("unit", "The cost of one unit, so 3,000 for the 5. These were sold at a loss"),
        ("line", "The cost of all 5 together"),
        ("none", "I am not sure. Leave the costs out, so that no profit is shown"),
    ]


def test_costs_can_be_left_out(asha, shop):
    answers = {"row_is": "sale", "cost_is": "none"}
    checked = asha.check(shop, asha.upload(shop, None, ODD_COSTS), answers=answers)
    assert checked["status"] == "ready"
    assert "Costs" not in [item["label"] for item in checked["preview"]]
    assert not any("cost" in text for text in checked["warnings"])
    asha.commit(shop, checked)
    profit = asha.figures(shop)["gross_profit"]
    assert (profit["value"], profit["reason"][:20]) == (None, "None of these sales ")


def test_one_notice_when_costs_do_not_fit(asha, shop, minimum):
    """Not one for every product that seems to be sold at a loss."""
    minimum(action_orders=1)
    answers = {"row_is": "sale", "cost_is": "unit"}
    asha.import_file(shop, None, ODD_COSTS, answers=answers)
    items = asha.get(f"/organisations/{shop}/metrics/attention", preset="all")
    assert items[0]["key"] == "costs_do_not_fit"
    assert items[0]["title"] == "The costs do not fit these sales"
    assert items[0]["detail"].startswith("2 of 3 order lines cost more than they were sold for")
    assert not any(item["key"].startswith("loss:") for item in items)
    found = asha.get(f"/organisations/{shop}/actions", preset="all")
    assert found["actions"] == []
    below = next(rule for rule in found["rules"] if rule["key"] == "below_cost")
    assert below["reason"].startswith("Most of these sales cost more than they were sold for")


# --- Files from before the app knew these columns ------------------------------


@pytest.fixture
def before(asha, shop, owner_sql) -> dict:
    """An import from before, which could not use five of its columns."""
    upload = asha.upload(shop, None, FILE)
    later = {"product_name", "category", "salesperson", "customer_type", "payment_method"}
    mapping = {key: name for key, name in upload["mapping"].items() if key not in later}
    done = asha.commit(shop, asha.check(shop, upload, mapping=mapping, **SINGLE))
    owner_sql.execute("update upload set recognised = recognised - 'fields_of'")
    return done


def test_the_next_file_starts_with_the_new_columns(asha, shop, before):
    upload = asha.upload(shop, None, FILE)
    assert upload["started_from"]["new_fields"] == [
        *("Product name", "Category", "Salesperson", "Payment method", "Customer type")
    ]
    assert upload["mapping"]["category"] == "Product_Category"
    assert upload["mapping"]["salesperson"] == "Sales_Rep"
    assert upload["answers"]["row_is"] == "sale"


def test_a_column_that_was_left_out_on_purpose_stays_out(asha, shop):
    upload = asha.upload(shop, None, FILE)
    mapping = {key: name for key, name in upload["mapping"].items() if key != "category"}
    asha.commit(shop, asha.check(shop, upload, mapping=mapping, **SINGLE))
    again = asha.upload(shop, None, FILE)
    assert "category" not in again["mapping"]
    assert again["started_from"]["new_fields"] == []


def test_an_old_import_says_what_it_can_give_now(asha, shop, before):
    path = f"/organisations/{shop}/uploads/{before['id']}"
    assert asha.get(path)["now_readable"] == [
        {"field": "Product name", "column": "Product_Name"},
        {"field": "Category", "column": "Product_Category"},
        {"field": "Salesperson", "column": "Sales_Rep"},
        {"field": "Payment method", "column": "Payment_Method"},
        {"field": "Customer type", "column": "Customer_Type"},
    ]
    items = asha.get(f"/organisations/{shop}/metrics/attention", preset="all")
    item = next(item for item in items if item["key"] == f"new_columns:{before['id']}")
    assert item["title"] == "file.csv has 5 columns that the app can use now"
    assert (item["action"], item["upload"]) == ("open_upload", before["id"])


def test_an_old_import_can_be_read_again_without_the_file(asha, shop, before):
    path = f"/organisations/{shop}/uploads/{before['id']}"
    upload = asha.send("POST", f"{path}/again", 201)
    assert (upload["status"], upload["filename"]) == ("draft", "file.csv")
    assert upload["mapping"]["category"] == "Product_Category"
    asha.commit(shop, asha.check(shop, upload, **SINGLE))
    assert asha.revenue(shop) == "2000"
    assert asha.figures(shop, category="Goods")["revenue"]["value"] == "1200"
    assert asha.get(path)["now_readable"] == []
    items = asha.get(f"/organisations/{shop}/metrics/attention", preset="all")
    assert not any(item["key"].startswith("new_columns") for item in items)


def test_only_a_finished_import_is_read_again(asha, ben, shop, before):
    draft = asha.upload(shop, None, FILE)
    asha.send("POST", f"/organisations/{shop}/uploads/{draft['id']}/again", 409)
    asha.add_member(shop, ben, "viewer")
    ben.send("POST", f"/organisations/{shop}/uploads/{before['id']}/again", 403)
