"""Products bought together, and the product table, against values worked out by
hand.

  300 orders with TEA and CUP      TEA in 401 orders, one of them with a
  100 orders with TEA and POT      returned JAR, which does not count
  100 orders with CUP and POT      CUP in 400, POT in 500, JAR in 200
  300 orders with POT only
  200 orders with JAR only
    1 order with TEA, JAR returned           1001 orders, 500 with two products

  TEA and CUP together 300, by chance 401 x 400 / 1001 = 160.2
      300 / 401 = 0.74813 of the TEA orders, 300 / 400 = 0.75 of the CUP orders
  TEA and POT together 100, by chance 401 x 500 / 1001 = 200.3, so not a pair
  CUP and POT together 100, by chance 400 x 500 / 1001 = 199.8, so not a pair
"""

import pytest

from tests.helpers import sales_csv

ALL = {"preset": "all"}


def baskets(together: int = 300) -> list[tuple[str, ...]]:
    return [
        *[("TEA", "CUP")] * together,
        *[("TEA", "POT")] * 100,
        *[("CUP", "POT")] * 100,
        *[("POT",)] * 300,
        *[("JAR",)] * 200,
        ("TEA", "-JAR"),
    ]


def sales(orders: list[tuple[str, ...]]) -> str:
    """The amounts differ within an order, or they could be its total, repeated."""
    return sales_csv(
        *(
            f"O{number},{line},{item.lstrip('-')},2026-01-05,"
            f"{f'-1,-{line + 5}' if item[0] == '-' else f'1,{line + 5}'}"
            for number, items in enumerate(orders)
            for line, item in enumerate(items)
        )
    )


def pairs(person, company, **params):
    return person.get(f"/organisations/{company}/analyses/pairs", **ALL, **params)


def test_pairs(asha, shop):
    asha.import_file(shop, "products", "Product ID,Name\nTEA,Green tea\n")
    asha.import_file(shop, "sales", sales(baskets()), "sales.csv")
    found = pairs(asha, shop)
    assert found["pairs"] == [
        {
            "first": "CUP",
            "first_name": None,
            "second": "TEA",
            "second_name": "Green tea",
            "together": 300,
            "by_chance": "160.2",
            "share_of_first": "0.75",
            "share_of_second": "0.74813",
        }
    ]
    assert (found["total"], found["reason"]) == (1, None)
    assert found["provenance"]["records_used"] == 1001
    assert found["provenance"]["uploads"][0]["filename"] == "sales.csv"


def test_a_page_past_the_end_keeps_the_total(asha, shop):
    asha.import_file(shop, "sales", sales(baskets()))
    past = pairs(asha, shop, offset=10)
    assert (past["pairs"], past["total"], past["reason"]) == ([], 1, None)
    url = f"/organisations/{shop}/metrics/breakdown/product"
    assert asha.get(url, **ALL, offset=10)["total"] == 4
    assert asha.get(url, **ALL, offset=10, search="zebra")["total"] == 0


def test_pairs_need_500_orders_with_two_products(asha, shop):
    asha.import_file(shop, "sales", sales(baskets(together=299)))
    found = pairs(asha, shop)
    assert found["pairs"] == []
    assert found["reason"] == (
        "This needs 500 orders with two or more products. This period has 499."
    )


def test_an_order_id_used_for_everything_is_left_out(asha, shop):
    """101 products in one order would make 5,050 pairs that mean nothing."""
    everything = tuple(f"P{number}" for number in range(101))
    asha.import_file(shop, "sales", sales([*baskets(), everything]))
    found = pairs(asha, shop)
    assert [item["together"] for item in found["pairs"]] == [300]
    assert found["provenance"]["excluded"] == [
        {"reason": "Orders with more than 100 different products", "count": 1}
    ]


def test_a_rare_pair_is_not_shown(asha, shop, minimum):
    """Nine orders together is a fluke, ten is the least that counts."""
    minimum(pairs_multi_item_orders=1)
    rare = [*[("TEA", "CUP")] * 9, *[("POT",)] * 91]
    asha.import_file(shop, "sales", sales(rare))
    found = pairs(asha, shop)
    assert (found["pairs"], found["reason"]) == (
        [],
        "No two products are bought together more often than by chance.",
    )
    asha.import_file(shop, "sales", sales([("TEA", "CUP"), *rare]))
    assert pairs(asha, shop)["pairs"][0]["together"] == 10


def test_pairs_without_sales(asha, shop):
    assert pairs(asha, shop)["needs_upload"] == "sales"


# --- The product table -------------------------------------------------------------

PRODUCTS = "Product ID,Name,Category,Unit cost\nTEA,Green tea,Drinks,6\nCUP,Tea cup,Ware,1\n"
ROWS = sales_csv(
    "A,1,TEA,2026-01-10,1,10",
    "A,2,CUP,2026-01-10,1,4",
    "B,1,TEA,2026-02-10,3,24",
    "B,2,CUP,2026-02-10,1,5",
    "B,3,POT,2026-02-10,1,71",
)
FEBRUARY = {"preset": "custom", "start": "2026-02-01", "end": "2026-02-22"}


@pytest.fixture
def shelf(asha, shop) -> str:
    asha.import_file(shop, "products", PRODUCTS)
    asha.import_file(shop, "sales", ROWS)
    return shop


def table(person, company, **params):
    found = person.get(f"/organisations/{company}/metrics/breakdown/product", **FEBRUARY, **params)
    return found, [row["key"] for row in found["groups"]]


def test_change_on_the_period_before(asha, shelf):
    """10 to 31 January, 22 days: tea 10, cups 4. February: 24, 5 and 71."""
    found, order = table(asha, shelf)
    assert order == ["POT", "TEA", "CUP"]
    assert [row["change"] for row in found["groups"]] == [None, "1.4", "0.25"]


def test_no_change_when_the_period_before_is_not_covered(asha, shelf):
    longer = {"preset": "custom", "start": "2026-02-01", "end": "2026-02-23"}
    found = asha.get(f"/organisations/{shelf}/metrics/breakdown/product", **longer)
    assert {row["change"] for row in found["groups"]} == {None}


@pytest.mark.parametrize(
    ("sort", "expected"),
    [
        ("quantity", ["TEA", "POT", "CUP"]),
        ("profit", ["TEA", "CUP", "POT"]),  # 24 - 18, 5 - 1, unknown
        ("lowest_margin", ["TEA", "CUP", "POT"]),  # 25%, 80%, unknown
    ],
)
def test_sorting(asha, shelf, sort, expected):
    assert table(asha, shelf, sort=sort)[1] == expected


def test_search_finds_ids_and_names_and_keeps_the_shares(asha, shelf):
    found, order = table(asha, shelf, search="tea")
    assert order == ["TEA", "CUP"]
    assert (found["total"], found["groups"][0]["share"]) == (2, "0.24")
    found, order = table(asha, shelf, search="kettle")
    assert (order, found["reason"]) == ([], "No product matches “kettle” in this period.")
