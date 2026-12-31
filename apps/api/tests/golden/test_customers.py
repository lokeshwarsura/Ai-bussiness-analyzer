"""Customer analyses against values worked out by hand.

Purchases up to 30 June 2026, the latest order:

  who  purchase days                 amounts              days quiet  buys  revenue
  A    10 Jan, 1 Mar, 1 May, 28 Jun  100 200 200 300               2     4      800
  B    20 Feb, 20 Apr, 20 Jun        100 100 100                  10     3      300
  C    25 Jun                        50                            5     1       50
  D    31 May                        90                           30     1       90
  E    12 Mar, 1 Apr, 11 May         20 40 60                     50     3      120
  F    22 Jan, 22 Feb, 22 Mar        500 500 500                 100     3     1500
  G    10 Feb                        40                          140     1       40
  H    2 Mar                         900                         120     1      900
  I    5 Jan, 30 Jun                 100 30, returned 80           0     2       50
  R    only a return of 20, so never a customer who bought

Limits, the 3rd and 6th of the nine values in order:
  days      0 2 [5] 10 30 [50] 100 120 140       -> 5 and 50
  buys      1 1 [1] 1 2 [3] 3 3 4                -> 1 and 3
  revenue   40 50 [50] 90 120 [300] 800 900 1500 -> 50 and 300

Scores (recent, often, value) and segment:
  A 3 3 3 best       B 2 2 2 regular    C first bought 5 days ago: new
  D 2 1 2 occasional E 2 2 2 regular    F 1 2 3 slipping
  G 1 1 1 quiet      H 1 1 3 slipping   I 3 2 1 regular

Gaps between purchase days:
  A 50 61 58   B 59 61   E 20 40   F 31 28   I 176
  in order 20 28 31 40 50 58 59 61 [61] 176      -> 9 in 10 are at most 61
"""

import pytest

from tests.helpers import sales_csv

HEADER = "Order ID,Line number,Product ID,Order date,Quantity,Line amount,Customer ID"
ORDERS = [
    ("", "2025-12-01", 10),
    ("A", "2026-01-10", 100),
    ("A", "2026-03-01", 200),
    ("A", "2026-05-01", 200),
    ("A", "2026-06-28", 300),
    ("B", "2026-02-20", 100),
    ("B", "2026-04-20", 100),
    ("B", "2026-06-20", 100),
    ("C", "2026-06-25", 50),
    ("D", "2026-05-31", 90),
    ("E", "2026-03-12", 20),
    ("E", "2026-04-01", 40),
    ("E", "2026-05-11", 60),
    ("F", "2026-01-22", 500),
    ("F", "2026-02-22", 500),
    ("F", "2026-03-22", 500),
    ("G", "2026-02-10", 40),
    ("H", "2026-03-02", 900),
    ("I", "2026-01-05", 100),
    ("I", "2026-01-09", -80),
    ("I", "2026-06-30", 30),
    ("R", "2026-04-04", -20),
    ("", "2026-06-30", 10),
]
ALL = {"preset": "all"}
MAY = {"preset": "custom", "start": "2026-05-01", "end": "2026-05-31"}


def sales(orders) -> str:
    return sales_csv(
        *(
            f"O{number},1,TEA,{day},{1 if amount > 0 else -1},{amount},{who}"
            for number, (who, day, amount) in enumerate(orders)
        ),
        header=HEADER,
    )


@pytest.fixture
def club(asha, shop, minimum) -> str:
    minimum(segments_customers=9)
    asha.import_file(shop, "sales", sales(ORDERS), "sales.csv")
    return shop


def read(person, company, what, **params):
    return person.get(f"/organisations/{company}/customers/{what}", **params)


def test_segments(asha, club):
    found = read(asha, club, "segments", **ALL)
    assert found["limits"] == {
        "recent_days": 5,
        "quiet_days": 50,
        "purchases_low": 1,
        "purchases_high": 3,
        "revenue_low": "50",
        "revenue_high": "300",
    }
    assert [
        (row["key"], row["customers"], row["share"], row["revenue"], row["revenue_share"])
        for row in found["segments"]
    ] == [
        ("best", 1, "0.111111", "800", "0.207792"),
        ("regular", 3, "0.333333", "470", "0.122078"),
        ("new", 1, "0.111111", "50", "0.012987"),
        ("occasional", 1, "0.111111", "90", "0.023377"),
        ("slipping", 2, "0.222222", "2400", "0.623377"),
        ("quiet", 1, "0.111111", "40", "0.01039"),
    ]


def test_where_the_segments_come_from(asha, club):
    provenance = read(asha, club, "segments", **ALL)["provenance"]
    assert provenance["records_used"] == 21
    assert provenance["excluded"] == [
        {"reason": "Orders without a customer ID", "count": 2},
        {"reason": "Customers with returns only", "count": 1},
    ]
    assert provenance["period"] == {"start": "2025-12-01", "end": "2026-06-30"}
    assert [upload["filename"] for upload in provenance["uploads"]] == ["sales.csv"]


@pytest.mark.parametrize(
    ("segment", "expected"),
    [("best", "A"), ("regular", "BEI"), ("new", "C"), ("occasional", "D"), ("slipping", "FH")],
)
def test_who_is_in_a_segment(asha, club, segment, expected):
    found = read(asha, club, "list", **ALL, segment=segment)
    assert "".join(sorted(row["customer_id"] for row in found["customers"])) == expected
    assert found["total"] == len(expected)


def test_too_few_customers_get_no_segments(asha, club, minimum):
    minimum(segments_customers=10)
    found = read(asha, club, "segments", **ALL)
    assert (found["segments"], found["limits"]) == ([], None)
    assert found["reason"] == "Segments need 10 customers with a purchase. Your data has 9."
    # The list still works, without a segment.
    listed = read(asha, club, "list", **ALL)
    assert (listed["total"], listed["customers"][0]["segment"]) == (9, None)


def test_the_real_minimum_is_100_customers(asha, shop):
    everyone = [(f"C{number}", "2026-01-05", 10) for number in range(100)]
    asha.import_file(shop, "sales", sales(everyone[:99]))
    assert read(asha, shop, "segments")["segments"] == []
    asha.import_file(shop, "sales", sales(everyone))
    assert sum(row["customers"] for row in read(asha, shop, "segments")["segments"]) == 100


def test_equal_customers_get_equal_scores(asha, shop, minimum):
    """Most people buy once, so both limits are 1. They must not be split up."""
    minimum(segments_customers=6)
    rows = [(who, "2026-01-05", 10) for who in "ABCDE"]
    rows += [("Z", "2026-01-05", 10), ("Z", "2026-03-05", 10)]
    asha.import_file(shop, "sales", sales(rows))
    found = read(asha, shop, "list", **ALL)["customers"]
    assert len({row["segment"] for row in found if row["customer_id"] != "Z"}) == 1
    limits = read(asha, shop, "segments", **ALL)["limits"]
    assert (limits["purchases_low"], limits["purchases_high"]) == (1, 1)


def test_segments_as_they_were(asha, club, minimum):
    """At the end of May neither C nor the June purchases exist."""
    minimum(segments_customers=8)
    listed = read(asha, club, "list", **MAY, sort="recent")
    assert [row["customer_id"] for row in listed["customers"]] == list("DEABFHGI")
    assert next(r for r in listed["customers"] if r["customer_id"] == "I")["revenue"] == "20"


def test_customers_whose_gap_is_over(asha, club):
    found = read(asha, club, "lapsing", **ALL)
    assert [
        (row["customer_id"], row["quiet_days"], row["usual_gap"], row["basis"])
        for row in found["customers"]
    ] == [("F", 100, 61, "all"), ("H", 120, 61, "all"), ("G", 140, 61, "all")]
    assert (found["total"], found["revenue"]) == (3, "2440")
    assert found["customers"][0]["why"] == (
        "No purchase for 100 days. 9 in 10 repeat purchases of your customers come within 61 days."
    )


def test_lapsing_a_page_at_a_time(asha, club):
    """The totals are those of the whole list on every page, also past the end."""
    pages = [read(asha, club, "lapsing", **ALL, limit=2, offset=offset) for offset in (0, 2, 4)]
    assert [[row["customer_id"] for row in page["customers"]] for page in pages] == [
        ["F", "H"],
        ["G"],
        [],
    ]
    assert [(page["total"], page["revenue"], page["reason"]) for page in pages] == [
        (3, "2440", None)
    ] * 3
    recent = read(asha, club, "lapsing", **ALL, sort="recent", limit=2, offset=1)
    assert [row["customer_id"] for row in recent["customers"]] == ["H", "G"]


def test_a_segment_has_its_own_usual_gap(asha, club, minimum):
    """Trade customers E and F: gaps 20 28 31 [40], so 40 days."""
    minimum(segments_customers=9, lapsing_group_gaps=4)
    asha.import_file(club, "customers", "Customer ID,Segment\nE,Trade\nF,Trade\nG,Retail\n")
    found = {
        row["customer_id"]: (row["usual_gap"], row["basis"], row["why"])
        for row in read(asha, club, "lapsing", **ALL)["customers"]
    }
    assert {who: row[:2] for who, row in found.items()} == {
        "E": (40, "segment"),
        "F": (40, "segment"),
        "G": (61, "all"),
        "H": (61, "all"),
    }
    assert "9 in 10 repeat purchases of Trade customers come within 40 days." in found["E"][2]


def test_a_customers_own_longest_gap(asha, shop):
    """K buys every 10 days, and once waited 12. Day 12 is usual, day 13 is not."""
    rows = [("K", day, 10) for day in ("2026-01-01", "2026-01-11", "2026-01-23", "2026-02-02")]
    rows += [("L", "2025-06-01", 5)]
    for last, expected in (("2026-02-14", []), ("2026-02-15", ["K"])):
        asha.import_file(shop, "sales", sales([*rows, ("", last, 1)]))
        found = read(asha, shop, "lapsing", **ALL)["customers"]
        own = [row for row in found if row["basis"] == "own"]
        assert [row["customer_id"] for row in own] == expected
    assert own[0]["why"] == (
        "No purchase for 13 days. Their longest gap between purchases was 12 days."
    )


def test_lapsing_needs_six_months(asha, shop):
    rows = [("A", "2026-01-01", 10), ("A", "2026-01-05", 10)]
    asha.import_file(shop, "sales", sales([*rows, ("B", "2026-06-29", 10)]))
    found = read(asha, shop, "lapsing", **ALL)
    assert (found["customers"], found["reason"]) == (
        [],
        "This needs 6 months of sales. Yours run from 1 Jan 2026 to 29 Jun 2026.",
    )
    asha.import_file(shop, "sales", sales([*rows, ("B", "2026-06-30", 10)]))
    assert read(asha, shop, "lapsing", **ALL)["total"] == 1


def test_lapsing_needs_somebody_who_came_back(asha, shop):
    asha.import_file(shop, "sales", sales([("A", "2026-01-01", 1), ("B", "2026-07-30", 1)]))
    assert "two different days" in read(asha, shop, "lapsing", **ALL)["reason"]


def test_subscribers_are_not_lapsing(asha, club):
    subscriptions = "Customer ID,Start date,End date\nF,2026-01-01,\nH,2026-01-01,2026-05-01\n"
    asha.import_file(club, "subscriptions", subscriptions)
    found = read(asha, club, "lapsing", **ALL)
    assert [row["customer_id"] for row in found["customers"]] == ["H", "G"]
    assert found["subscribers_left_out"] == 1


def test_coming_back(asha, club):
    """By month of first purchase. Second purchase day, in days after the first:
    January A 50, F 31, I 176. February B 59, G none. March E 20, H none."""
    found = read(asha, club, "cohorts", **ALL)
    assert found["windows"] == [30, 90, 180, 365]
    assert [(row["month"], row["customers"], row["came_back"]) for row in found["months"]] == [
        ("2026-06-01", 1, [None, None, None, None]),
        ("2026-05-01", 1, ["0", None, None, None]),
        ("2026-03-01", 2, ["0.5", "0.5", None, None]),
        ("2026-02-01", 2, ["0", "0.5", None, None]),
        ("2026-01-01", 3, ["0", "0.666667", None, None]),
    ]


def test_customer_figures(asha, club):
    """May: A, D and E bought for 200 + 90 + 60, D for the first time.
    The 31 days before: B and E, of whom E came back. Before that A, E, F and H
    bought, and only E came back, so 1 in 4."""
    figures = {row["key"]: row for row in read(asha, club, "summary", **MAY)["figures"]}
    assert {key: row["value"] for key, row in figures.items()} == {
        "customers": "3",
        "new_customers": "1",
        "retention": "0.5",
        "revenue_per_customer": "116.6667",
    }
    before = {key: row["comparisons"][0] for key, row in figures.items()}
    assert (before["customers"]["value"], before["customers"]["change"]) == ("2", "0.5")
    assert (before["retention"]["value"], before["retention"]["change"]) == ("0.25", "0.25")
    assert "not above zero" in before["new_customers"]["reason"]
    assert before["new_customers"]["value"] == "0", "known, although it gives no percentage"
    assert figures["customers"]["provenance"]["records_used"] == 3


def test_nobody_is_new_at_the_start_of_the_data(asha, club):
    figures = {row["key"]: row for row in read(asha, club, "summary", **ALL)["figures"]}
    assert figures["customers"]["value"] == "9"
    assert figures["new_customers"]["value"] is None
    assert "1 Dec 2025" in figures["new_customers"]["reason"]
    assert figures["retention"]["value"] is None


def test_without_customer_ids_nothing_is_guessed(asha, shop):
    asha.import_file(shop, "sales", sales([("", "2026-01-05", 10)]))
    for what in ("segments", "lapsing", "cohorts", "list"):
        found = read(asha, shop, what, **ALL)
        assert "customer ID" in found["reason"]
        assert found["needs_upload"] == "sales"
    for figure in read(asha, shop, "summary", **ALL)["figures"]:
        assert figure["value"] is None


def test_without_sales_nothing_is_guessed(asha, shop):
    for what in ("segments", "lapsing", "cohorts", "list"):
        found = read(asha, shop, what)
        assert found["needs_upload"] == "sales"
        assert found["reason"]


# --- One customer ----------------------------------------------------------------


def test_one_customer(asha, club):
    asha.import_file(
        club, "customers", "Customer ID,Sign-up date,Region,Segment\nF,2026-01-20,North,\n"
    )
    found = read(asha, club, "customer", customer_id="F")
    assert (found["region"], found["signup_date"]) == ("North", "2026-01-20")
    assert (found["purchases"], found["revenue"]) == (3, "1500")
    scores = found["scores"]
    assert (scores["recency"], scores["frequency"], scores["value"]) == (1, 2, 3)
    assert (scores["segment"], found["lapsing"]) == ("slipping", True)
    assert found["suggestion"] == {
        "title": "Contact them personally",
        "because": [
            "No purchase for 100 days. 9 in 10 repeat purchases of your customers come within "
            "61 days.",
            "They are in your top third of customers by revenue.",
        ],
    }


@pytest.mark.parametrize(
    ("customer", "title"),
    [
        ("A", "Thank them, and ask for a review"),
        ("C", "Invite them to buy again"),
        ("G", "Send them a reminder"),
        ("D", None),
    ],
)
def test_suggestions(asha, club, customer, title):
    suggestion = read(asha, club, "customer", customer_id=customer)["suggestion"]
    assert (suggestion and suggestion["title"]) == title


def test_a_customer_who_only_returned_something(asha, club):
    found = read(asha, club, "customer", customer_id="R")
    assert (found["orders"], found["purchases"], found["revenue"]) == (1, 0, "-20")
    assert found["scores"] is None
    assert found["suggestion"] is None
    assert "not bought anything" in found["no_scores_reason"]


DOLLARS = sales_csv(
    "X1,1,TEA,2026-06-01,1,70,U",
    "X2,1,TEA,2026-06-02,1,70,U",
    "X3,1,TEA,2026-06-03,1,70,F",
    header=HEADER,
)


def test_orders_in_another_currency_are_left_out_and_counted(asha, club):
    asha.import_file(club, "sales", DOLLARS, currency="USD")
    only = read(asha, club, "customer", customer_id="U")
    assert (only["orders"], only["revenue"], only["orders_in_other_currencies"]) == (0, None, 2)
    assert only["no_scores_reason"] == (
        "Their orders are in another currency than INR, so they are in no segment."
    )
    both = read(asha, club, "customer", customer_id="F")
    assert (both["orders"], both["revenue"], both["orders_in_other_currencies"]) == (3, "1500", 1)


def test_a_customer_when_there_are_no_sales(asha, shop):
    asha.import_file(shop, "customers", "Customer ID,Region\nF,North\n")
    found = read(asha, shop, "customer", customer_id="F")
    assert found["no_scores_reason"] == "Upload your sales to see this."


def test_a_page_past_the_end_keeps_the_total(asha, club):
    for offset in (0, 8, 9, 50):
        assert read(asha, club, "list", **ALL, limit=4, offset=offset)["total"] == 9
    best = read(asha, club, "list", **ALL, segment="best", offset=50)
    assert (best["total"], best["customers"]) == (1, [])
    url = f"/organisations/{club}/metrics/orders"
    assert asha.get(url, **ALL, offset=500)["total"] == asha.get(url, **ALL)["total"] > 0


def test_an_unknown_customer(asha, club):
    read(asha, club, "customer", customer_id="nobody", status=404)


def test_the_figures_of_one_customer_come_from_the_sales_figures(asha, club):
    assert asha.revenue(club, customer="F") == "1500"
    assert read(asha, club, "list", **ALL, search="f")["total"] == 1
    # % and _ are ordinary characters, not wildcards.
    assert read(asha, club, "list", **ALL, search="%")["total"] == 0
    assert read(asha, club, "list", **ALL, search="_")["total"] == 0


# --- Subscriptions ---------------------------------------------------------------

SUBSCRIPTIONS = """Customer ID,Start date,End date,Plan
S1,2026-01-01,,Basic
S2,2026-01-15,2026-03-10,Basic
S3,2026-02-01,2026-02-28,Basic
S3,2026-03-01,,Plus
S4,2026-02-10,2026-03-31,Basic
S5,2026-04-05,,Basic
S6,2026-01-20,2026-02-05,Basic
S6,2026-02-20,,Basic
"""


def test_churn(asha, shop):
    """1 February: S1 S2 S3 S6, and all four are there on 1 March. S3 changed
    plan and S6 came back. 1 March: S1 S2 S3 S4 S6, of whom S2 and S4 left.
    April is not over: the last thing known happened on the 5th."""
    asha.import_file(shop, "subscriptions", SUBSCRIPTIONS, "subscriptions.csv")
    found = read(asha, shop, "churn")
    assert found["known_until"] == "2026-04-05"
    assert [
        (row["month"], row["subscribers"], row["cancelled"], row["rate"]) for row in found["months"]
    ] == [
        ("2026-01-01", 1, 0, "0"),
        ("2026-02-01", 4, 0, "0"),
        ("2026-03-01", 5, 2, "0.4"),
    ]
    subscribers, churn = found["figures"]
    assert subscribers["value"] == "4"
    assert (churn["value"], churn["label"]) == ("0.4", "Churn in March 2026")
    assert churn["comparisons"][0]["change"] == "0.4"
    assert churn["provenance"]["records_used"] == 8


def test_churn_needs_two_full_months(asha, shop):
    rows = "Customer ID,Start date,End date\nS1,2026-01-02,\nS2,2026-02-03,2026-03-30\n"
    asha.import_file(shop, "subscriptions", rows)
    found = read(asha, shop, "churn")
    assert found["months"] == []
    assert found["figures"][1]["reason"] == (
        "Churn needs 2 full calendar months with subscribers. Your data has 1."
    )


def test_a_planned_end_is_not_known_yet(asha, shop):
    rows = "Customer ID,Start date,End date\nS1,2026-01-01,2099-01-01\nS2,2026-03-05,\n"
    asha.import_file(shop, "subscriptions", rows)
    found = read(asha, shop, "churn")
    assert found["known_until"] == "2026-03-05"
    assert found["figures"][0]["value"] == "2"


def test_no_subscriptions(asha, shop):
    found = read(asha, shop, "churn")
    assert [figure["needs_upload"] for figure in found["figures"]] == ["subscriptions"] * 2
