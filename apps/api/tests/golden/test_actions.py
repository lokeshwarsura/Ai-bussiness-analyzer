"""Suggestions against figures worked out by hand from the rows below.

product  orders  each sold for  discount  cost   revenue  profit
TEA      3       90             10        50     270       120
MUG      3       60             40        80     180       -60
CUP      3       40             none      45     120       -15

Discount: discounts / (revenue + discounts)
  TEA        30 / 300                     = 0.1
  MUG       120 / 300                     = 0.4
  CUP         0 / 120                     = 0
  all       150 / (570 + 150)             = 0.20833333  -> 0.208333
Tableware is MUG and CUP: revenue 300, profit -75, margin -0.25,
  discount 120 / 420                      = 0.28571429  -> 0.285714
"""

from dataclasses import replace

import pytest

from app.analytics import runs
from app.core.jobs import run_all, run_next
from app.insights.actions import beyond_luck
from tests.helpers import sales_csv

HEADER = "Order ID,Line number,Product ID,Order date,Quantity,Line amount,Unit cost,Discount amount"
SOLD = [
    f"{product}{day},1,{product},2026-03-0{day},1,{amount},{cost},{discount}"
    for product, amount, cost, discount in (
        ("TEA", 90, 50, 10),
        ("MUG", 60, 80, 40),
        ("CUP", 40, 45, ""),
    )
    for day in (1, 2, 3)
]
PRODUCTS = (
    "Product ID,Name,Category\nTEA,Green tea,Drinks\nMUG,Big mug,Tableware\nCUP,Cup,Tableware\n"
)
RULES = [
    "below_cost_discounted",
    "below_cost",
    "channel_below_spend",
    "overdue",
    "may_cancel",
    "unhappy_reviews",
    "bought_together",
]
ALL = {"preset": "all"}


def read(person, company, **params):
    return person.get(f"/organisations/{company}/actions", **(params or ALL))


def by_rule(found) -> dict[str, list[dict]]:
    return {
        rule["key"]: [item for item in found["actions"] if item["rule"] == rule["key"]]
        for rule in found["rules"]
    }


def evidence(action) -> dict[str, str]:
    return {item["key"]: item["value"] for item in action["evidence"]}


@pytest.fixture
def losses(asha, shop, minimum) -> str:
    minimum(action_orders=3)
    asha.import_file(shop, "products", PRODUCTS, "products.csv")
    asha.import_file(shop, "sales", sales_csv(*SOLD, header=HEADER), "sales.csv")
    return shop


def test_sold_below_cost(asha, losses):
    found = by_rule(read(asha, losses))
    category, product = found["below_cost_discounted"]
    assert category["title"] == "Give smaller discounts on Tableware"
    assert category["link"] == {"screen": "sales", "product": None, "category": "Tableware"}
    assert evidence(category) == {
        "gross_profit": "-75",
        "gross_margin": "-0.25",
        "discount_rate": "0.285714",
        "discount_rate_all": "0.208333",
    }
    assert product["title"] == "Give smaller discounts on Big mug"
    assert product["link"] == {"screen": "sales", "product": "MUG", "category": None}
    assert evidence(product) == {
        "gross_profit": "-60",
        "gross_margin": "-0.333333",
        "discount_rate": "0.4",
        "discount_rate_all": "0.208333",
    }
    # No discount, so the discount is not why.
    (cup,) = found["below_cost"]
    assert cup["title"] == "Check the price and the cost of Cup"
    assert evidence(cup) == {"revenue": "120", "gross_profit": "-15", "gross_margin": "-0.125"}


def test_large_losses_do_not_hide_others(asha, shop, minimum):
    """P0 to P11 lose 40 on each of 3 orders, with a discount. CUP loses 5 without
    one. L0 to L204 lose more than any of them, but on one order each."""
    minimum(action_orders=3)
    rows = [f"P{n}-{day},1,P{n},2026-03-0{day},1,60,100,40" for n in range(12) for day in (1, 2, 3)]
    rows += [f"C{day},1,CUP,2026-03-0{day},1,40,45," for day in (1, 2, 3)]
    rows += [f"L{n},1,L{n},2026-03-04,1,500,700," for n in range(205)]
    asha.import_file(shop, "sales", sales_csv(*rows, header=HEADER))
    found = by_rule(read(asha, shop))
    assert [item["link"]["product"] for item in found["below_cost_discounted"]] == [
        "P0",
        "P1",
        "P10",
    ]
    assert [item["link"]["product"] for item in found["below_cost"]] == ["CUP"]


def test_the_evidence_is_what_the_screens_show(asha, losses):
    category = by_rule(read(asha, losses))["below_cost_discounted"][0]
    screen = asha.figures(losses, category="Tableware")
    for figure in category["evidence"][:2]:
        shown = screen[figure["key"]]
        for part in ("value", "label", "unit", "comparisons", "coverage"):
            assert figure[part] == shown[part]
        for part in ("definition", "period", "records_used", "excluded", "uploads"):
            assert figure["provenance"][part] == shown["provenance"][part]


def test_every_figure_says_where_it_comes_from(asha, losses):
    actions = read(asha, losses)["actions"]
    assert actions
    for figure in (figure for action in actions for figure in action["evidence"]):
        origin = figure["provenance"]
        assert origin["definition"] and origin["records_used"] and origin["uploads"]


def test_discounts_leave_returns_out(asha, losses):
    returned = sales_csv("R1,1,MUG,2026-03-03,-1,-60,80,40", header=HEADER)
    asha.import_file(losses, "sales", returned, "returns.csv")
    mug = by_rule(read(asha, losses))["below_cost_discounted"][1]
    assert evidence(mug)["discount_rate"] == "0.4"
    assert evidence(mug)["gross_profit"] == "-40"
    rate = next(item for item in mug["evidence"] if item["key"] == "discount_rate")
    assert rate["provenance"]["records_used"] == 3
    assert rate["provenance"]["excluded"] == [{"reason": "Returned order lines", "count": 1}]


def test_without_discounts_only_the_loss_is_known(asha, shop, minimum):
    minimum(action_orders=3)
    rows = [row.rsplit(",", 1)[0] for row in SOLD]
    asha.import_file(shop, "sales", sales_csv(*rows, header=HEADER.rsplit(",", 1)[0]))
    found = read(asha, shop)
    assert [item["title"] for item in by_rule(found)["below_cost"]] == [
        "Check the price and the cost of MUG",
        "Check the price and the cost of CUP",
    ]
    rule = found["rules"][0]
    assert (rule["found"], rule["needs_upload"]) == (0, "sales")
    assert rule["reason"].startswith("None of these sales has a discount recorded.")


def test_a_few_orders_are_not_a_pattern(asha, losses, minimum):
    # Tableware has 6 orders and each product 3.
    minimum(action_orders=7)
    found = read(asha, losses)
    assert found["actions"] == []
    assert found["rules"][0]["reason"] == "Nothing matches in this period."


def test_a_partly_known_cost_is_no_evidence_of_a_loss(asha, losses):
    asha.import_file(losses, "sales", sales_csv("X1,1,CUP,2026-03-04,1,500,,", header=HEADER))
    assert by_rule(read(asha, losses))["below_cost"] == []


def test_a_channel_that_brought_in_less_than_it_cost(asha, losses):
    days = [f"2026-02-{day:02}" for day in range(4, 29)] + ["2026-03-01", "2026-03-02"]
    rows = [f"{day},Social,100,60\n{day},Search,100,150\n{day},Print,100,\n" for day in days]
    path = "Date,Channel,Spend,Attributed revenue\n"
    asha.import_file(losses, "marketing", path + "".join(rows))
    dates = {"preset": "custom", "start": "2026-02-04", "end": "2026-03-03"}
    # 27 days of marketing.
    found = read(asha, losses, **dates)
    assert by_rule(found)["channel_below_spend"] == []
    assert found["rules"][2]["reason"] == ("This needs 28 days of marketing. This period has 27.")
    asha.import_file(losses, "marketing", path + "2026-03-03,Social,100,60\n")
    (social,) = by_rule(read(asha, losses, **dates))["channel_below_spend"]
    assert social["title"] == "Review what you spend on Social"
    assert social["link"] == {"screen": "marketing", "product": None, "category": None}
    assert evidence(social) == {
        "spend": "2800",
        "attributed_revenue": "1680",
        "return_on_ad_spend": "0.6",
    }
    # Marketing covers the same days as the rest, not its own latest ones.
    assert social["evidence"][0]["provenance"]["period"] == {
        "start": "2026-02-04",
        "end": "2026-03-03",
    }


def test_a_new_channel_is_not_judged_yet(asha, shop):
    """28 days of Search, and one day of Social that has brought in nothing so far."""
    rows = "".join(f"2026-01-{day:02},Search,10,50\n" for day in range(1, 29))
    header = "Date,Channel,Spend,Attributed revenue\n"
    asha.import_file(shop, "marketing", header + rows + "2026-01-28,Social,500,0\n")
    assert read(asha, shop)["actions"] == []
    # A weekly file has few rows. Its first and last day are what counts.
    weeks = "".join(f"2026-01-{day:02},Social,500,0\n" for day in (1, 8, 15, 22))
    asha.import_file(shop, "marketing", header + weeks)
    (social,) = read(asha, shop)["actions"]
    assert social["title"] == "Review what you spend on Social"


def test_nothing_uploaded(asha, shop):
    found = read(asha, shop)
    assert (found["actions"], found["period"]) == ([], None)
    assert [rule["key"] for rule in found["rules"]] == RULES
    assert [rule["needs_upload"] for rule in found["rules"]] == [
        "sales",
        "sales",
        "marketing",
        "sales",
        "subscriptions",
        "reviews",
        "sales",
    ]
    assert all(rule["reason"] for rule in found["rules"])


def test_marketing_alone_is_enough(asha, shop):
    rows = "".join(f"2026-01-{day:02},TV,10,1\n" for day in range(1, 32))
    asha.import_file(shop, "marketing", "Date,Channel,Spend,Attributed revenue\n" + rows)
    found = read(asha, shop)
    assert found["period"] == {"start": "2026-01-01", "end": "2026-01-31"}
    assert [item["title"] for item in found["actions"]] == ["Review what you spend on TV"]


@pytest.mark.parametrize(
    ("unhappy", "reviews", "expected"),
    [
        (0, 20, False),
        (3, 20, False),  # 2 expected; 3 or more happens in 32 of 100 such products
        (6, 20, False),  # 1.1 of 100
        (7, 20, True),  # 0.2 of 100
        (20, 20, True),
    ],
)
def test_beyond_luck(unhappy, reviews, expected):
    # 2 of 20 are usual. Ten products are looked at, so each gets a tenth of the 1 in 20.
    enough = beyond_luck(unhappy, reviews, others_unhappy=100, others=1000, products=10)
    assert enough is expected


def test_a_rule_says_that_its_analysis_is_still_running(asha, losses):
    rows = "".join(f"MUG,The handle broke {number},1\n" for number in range(60))
    file = asha.upload(losses, "reviews", "Product ID,Review,Rating\n" + rows)
    checked = asha.check(losses, file)
    path = f"/organisations/{losses}/uploads/{checked['id']}/commit"
    asha.send("POST", path, json={"skip_rejected": False})
    run_next()  # the import, and not yet the analysis
    waiting = {rule["key"]: rule for rule in read(asha, losses)["rules"]}["unhappy_reviews"]
    assert (waiting["waiting"], waiting["reason"]) == (True, "This is being worked out.")
    run_all()
    done = {rule["key"]: rule for rule in read(asha, losses)["rules"]}
    assert not any(rule["waiting"] for rule in done.values())
    # Reviews are read all together, whatever period is chosen.
    assert done["unhappy_reviews"]["reason"] == "Nothing matches in your data."


def test_a_rule_says_that_its_analysis_can_be_started(asha, losses, monkeypatch):
    rows = "".join(f"MUG,The handle broke {number},1\n" for number in range(60))
    asha.import_file(losses, "reviews", "Product ID,Review,Rating\n" + rows)

    def starts() -> dict:
        rules = read(asha, losses)["rules"]
        return {rule["key"]: rule["can_start"] for rule in rules if rule["can_start"]}

    assert starts() == {}
    # As after an update that changes the method: the old result no longer counts.
    changed = replace(runs.ANALYSES["review_themes"], version=99)
    monkeypatch.setitem(runs.ANALYSES, "review_themes", changed)
    assert starts() == {"unhappy_reviews": "review_themes"}


def test_the_demo_has_something_for_every_kind_of_data(asha):
    company = asha.send("POST", "/demo-company", 201)["id"]
    run_all()
    found = read(asha, company)
    groups = by_rule(found)
    assert any("Down pillow" in item["title"] for item in groups["below_cost_discounted"])
    assert "Down pillow" in groups["unhappy_reviews"][0]["title"]
    assert groups["bought_together"] and groups["overdue"] and groups["may_cancel"]
    assert all(len(items) <= 3 for items in groups.values())
    assert [rule["found"] for rule in found["rules"]] == [len(items) for items in groups.values()]

    late = asha.get(f"/organisations/{company}/customers/lapsing", **ALL)
    assert evidence(groups["overdue"][0]) == {
        "overdue_customers": str(late["total"]),
        "overdue_revenue": late["revenue"],
    }
    pair = asha.get(f"/organisations/{company}/analyses/pairs", **ALL)["pairs"][0]
    shown = evidence(groups["bought_together"][0])
    assert shown["orders_with_both"] == str(pair["together"])
    assert shown["by_chance"] == pair["by_chance"]
    assert shown["also_bought"] == max(pair["share_of_first"], pair["share_of_second"], key=float)
    risk = asha.get(f"/organisations/{company}/analyses/churn-risk")
    assert evidence(groups["may_cancel"][0])["may_cancel"] == str(risk["total"])
