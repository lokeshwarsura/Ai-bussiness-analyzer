"""Every figure against values worked out by hand from the rows below.

March 2026, the period under test:

  order  line  product  qty   amount    unit cost      profit
  C1     1     TEA       1     99.99    60 (sales)      39.99
  C1     2     CUP       3    150.00    20 (products)   90.00
  C2     1     TEA      -1    -99.99    60 (sales)     -39.99   a return
  C3     1     POT       2    500.10    none            left out
  C4     1     CUP       0.5   25.015   20 (products)   15.015

  revenue         99.99 + 150 - 99.99 + 500.10 + 25.015 = 675.115
  orders          C1 C2 C3 C4                           = 4
  average         675.115 / 4                           = 168.77875   -> 168.7788
  with a cost     675.115 - 500.10                      = 175.015
  gross profit    39.99 + 90 - 39.99 + 15.015           = 105.015
  margin          105.015 / 175.015                     = 0.60003428  -> 0.600034
  coverage        175.015 / 675.115                     = 0.25923732  -> 0.259237

29 January to 28 February 2026, the 31 days before:
  revenue 300 + 100 = 400, orders 2, average 200

March 2025, the same period last year:
  revenue 200 + 50 = 250, orders 1, average 250
"""

from decimal import Decimal

import pytest

from tests.helpers import sales_csv

HEADER = "Order ID,Line number,Product ID,Order date,Quantity,Line amount,Unit cost,Region,Channel"
SALES = sales_csv(
    "A0,1,TEA,2025-02-20,1,100,60,South,Shop",
    "A1,1,TEA,2025-03-10,2,200,60,South,Shop",
    "A1,2,CUP,2025-03-10,1,50,,South,Shop",
    "B1,1,TEA,2026-02-03,3,300,60,North,Online",
    "B2,1,CUP,2026-02-28,2,100,,South,Shop",
    "C1,1,TEA,2026-03-01,1,99.99,60,South,Online",
    "C1,2,CUP,2026-03-01,3,150,,South,Online",
    "C2,1,TEA,2026-03-15,-1,-99.99,60,South,Online",
    "C3,1,POT,2026-03-31,2,500.10,,North,Shop",
    "C4,1,CUP,2026-03-31,0.5,25.015,,,Shop",
    header=HEADER,
)
PRODUCTS = (
    "Product ID,Name,Category,Unit cost\n"
    "TEA,Green tea,Drinks,999\n"  # never used: every TEA line has its own cost
    "CUP,Cup,Tableware,20\n"
    "POT,Teapot,Tableware,\n"
)
MARCH = {"preset": "custom", "start": "2026-03-01", "end": "2026-03-31"}


@pytest.fixture
def books(asha, shop) -> str:
    asha.import_file(shop, "products", PRODUCTS, "products.csv")
    asha.import_file(shop, "sales", SALES, "sales.csv")
    return shop


def test_every_figure(asha, books):
    figures = asha.figures(books, **MARCH)
    assert {key: figure["value"] for key, figure in figures.items()} == {
        "revenue": "675.115",
        "orders": "4",
        "average_order_value": "168.7788",
        "gross_profit": "105.015",
        "gross_margin": "0.600034",
    }
    assert figures["gross_profit"]["coverage"] == "0.259237"
    assert figures["revenue"]["coverage"] is None


def test_growth(asha, books):
    figures = asha.figures(books, **MARCH)
    changes = {
        key: [(c["value"], c["change"]) for c in figures[key]["comparisons"]]
        for key in ("revenue", "orders", "average_order_value")
    }
    assert changes == {
        "revenue": [("400", "0.687788"), ("250", "1.70046")],
        "orders": [("2", "1"), ("1", "3")],
        "average_order_value": [("200", "-0.156106"), ("250", "-0.324885")],
    }


def test_profit_is_not_compared_when_costs_are_missing(asha, books):
    for comparison in asha.figures(books, **MARCH)["gross_profit"]["comparisons"]:
        assert comparison["change"] is None
        assert "no unit cost" in comparison["reason"]


def test_growth_needs_the_whole_earlier_period(asha, books):
    """Data starts on 20 February 2025, so that month is incomplete."""
    period = {"preset": "custom", "start": "2026-02-01", "end": "2026-02-28"}
    previous, last_year = asha.figures(books, **period)["revenue"]["comparisons"]
    assert previous["reason"] == "There is nothing to compare with in that period."
    assert "20 Feb 2025" in last_year["reason"]


def _files(provenance):
    return [upload["filename"] for upload in provenance["uploads"]]


def test_provenance(asha, books):
    figures = asha.figures(books, **MARCH)
    revenue = figures["revenue"]["provenance"]
    assert revenue["definition"].startswith("Sum of line amounts")
    assert revenue["period"] == {"start": "2026-03-01", "end": "2026-03-31"}
    assert (revenue["records_used"], revenue["excluded"]) == (5, [])
    assert _files(revenue) == ["sales.csv"]
    profit = figures["gross_profit"]["provenance"]
    assert profit["records_used"] == 4
    assert profit["excluded"] == [{"reason": "Order lines with no unit cost", "count": 1}]
    # Costs come from the products file, and so do the categories of a filter.
    assert _files(profit) == ["products.csv", "sales.csv"]
    filtered = asha.figures(books, **MARCH, category="Tableware")["revenue"]["provenance"]
    assert _files(filtered) == ["products.csv", "sales.csv"]


@pytest.mark.parametrize(
    ("dimension", "expected"),
    [
        ("product", {"POT": "500.1", "CUP": "175.015", "TEA": "0"}),
        ("category", {"Tableware": "675.115", "Drinks": "0"}),
        ("region", {"North": "500.1", "South": "150", None: "25.015"}),
        ("channel", {"Shop": "525.115", "Online": "150"}),
    ],
)
def test_breakdowns(asha, books, dimension, expected):
    path = f"/organisations/{books}/metrics/breakdown/{dimension}"
    groups = asha.get(path, **MARCH)["groups"]
    assert {group["key"]: group["revenue"] for group in groups} == expected
    assert sum(Decimal(group["revenue"]) for group in groups) == Decimal("675.115")


def test_breakdown_profit(asha, books):
    path = f"/organisations/{books}/metrics/breakdown/product"
    groups = {group["key"]: group for group in asha.get(path, **MARCH)["groups"]}
    assert groups["POT"]["gross_profit"] is None
    assert (groups["CUP"]["gross_profit"], groups["CUP"]["quantity"]) == ("105.015", "3.5")
    assert (groups["TEA"]["gross_profit"], groups["TEA"]["gross_margin"]) == ("0", None)


def test_a_breakdown_with_no_column_says_so(asha, books):
    found = asha.get(f"/organisations/{books}/metrics/breakdown/campaign", **MARCH)
    assert found["groups"] == []
    assert "no campaign column" in found["reason"]


@pytest.mark.parametrize(
    "period",
    [MARCH, {"preset": "all"}, {"preset": "last_12_months"}, {"preset": "last_90_days"}],
)
def test_the_trend_adds_up_to_the_total(asha, books, period):
    buckets = asha.get(f"/organisations/{books}/metrics/over-time", **period)["buckets"]
    figures = asha.figures(books, **period)
    assert sum(Decimal(b["revenue"]) for b in buckets) == Decimal(figures["revenue"]["value"])
    assert sum(b["orders"] for b in buckets) == int(figures["orders"]["value"])


def test_trend_buckets(asha, books):
    trend = asha.get(f"/organisations/{books}/metrics/over-time", preset="all")
    assert trend["grain"] == "month"
    first, second, *_, last = trend["buckets"]
    assert (first["start"], first["revenue"], first["partial"]) == ("2025-02-20", "100", True)
    assert (second["revenue"], second["partial"]) == ("250", False)
    assert (last["revenue"], last["partial"]) == ("675.115", False)
    assert len(trend["buckets"]) == 14


def test_filters_change_every_figure_together(asha, books):
    online = asha.figures(books, **MARCH, channel="Online")
    assert (online["revenue"]["value"], online["orders"]["value"]) == ("150", "2")
    assert asha.revenue(books, **MARCH, region="") == "25.015"


def test_orders_lead_back_to_the_file_and_row(asha, books):
    found = asha.get(f"/organisations/{books}/metrics/orders", **MARCH, sort="largest")
    assert found["total"] == 4
    assert [order["order_id"] for order in found["orders"]] == ["C3", "C1", "C4", "C2"]
    order = asha.get(f"/organisations/{books}/metrics/order", order_id="C1")
    assert order["revenue"] == "249.99"
    assert [(line["filename"], line["row_number"]) for line in order["lines"]] == [
        ("sales.csv", 7),
        ("sales.csv", 8),
    ]


def test_the_lines_of_the_orders_add_up_to_the_figures(asha, books):
    """What an owner gets by opening every order and calculating it themselves."""
    path = f"/organisations/{books}/metrics"
    orders = asha.get(f"{path}/orders", **MARCH)["orders"]
    lines = [
        line
        for order in orders
        for line in asha.get(f"{path}/order", order_id=order["order_id"])["lines"]
    ]
    costed = [line for line in lines if line["unit_cost"] is not None]
    profit = sum(
        Decimal(line["amount"]) - Decimal(line["quantity"]) * Decimal(line["unit_cost"])
        for line in costed
    )
    figures = asha.figures(books, **MARCH)
    assert sum(Decimal(line["amount"]) for line in lines) == Decimal(figures["revenue"]["value"])
    assert profit == Decimal(figures["gross_profit"]["value"])
    assert {line["cost_from"]["filename"] for line in costed if line["cost_from"]} == {
        "products.csv"
    }


def test_no_data_means_not_available_never_zero(asha, shop):
    for figure in asha.figures(shop).values():
        assert figure["value"] is None
        assert figure["needs_upload"] == "sales"


def test_a_period_without_orders_is_not_available(asha, books):
    period = {"preset": "custom", "start": "2025-06-01", "end": "2025-06-30"}
    revenue = asha.figures(books, **period)["revenue"]
    assert (revenue["value"], revenue["reason"]) == (None, "There are no orders in this period.")


def test_a_period_with_only_returns(asha, books):
    period = {"preset": "custom", "start": "2026-03-15", "end": "2026-03-15"}
    figures = asha.figures(books, **period)
    assert figures["revenue"]["value"] == "-99.99"
    assert figures["gross_margin"]["value"] is None


def test_profit_without_any_cost_is_not_available(asha, shop):
    asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,100"))
    profit = asha.figures(shop)["gross_profit"]
    assert (profit["value"], profit["needs_upload"]) == (None, "products")


def test_currencies_are_never_mixed(asha, books):
    dollars = sales_csv("D1,1,TEA,2026-03-05,1,1000")
    asha.import_file(books, "sales", dollars, currency="USD")
    revenue = asha.figures(books, **MARCH)["revenue"]
    assert (revenue["value"], revenue["currency"]) == ("675.115", "INR")
    assert revenue["provenance"]["excluded"] == [
        {"reason": "Order lines in a currency other than INR", "count": 1}
    ]
