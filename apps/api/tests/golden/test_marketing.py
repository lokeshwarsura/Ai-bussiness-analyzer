"""Marketing figures against values worked out by hand from the rows below.

March 2026, the period under test:

  channel  spend    clicks  attributed revenue
  Search   100.10   50      300.30
  Search   200.00   30      not recorded
  Social   150.05   none    0
  Print     49.85   none    not recorded
  Email      0      10      75.50

  spend            100.10 + 200 + 150.05 + 49.85 + 0 = 500
  clicks           50 + 30 + 10                      = 90
  revenue          300.30 + 0 + 75.50                = 375.80
    recorded for   100.10 + 150.05 + 0               = 250.15 of the spend
  return           375.80 / 250.15                   = 1.50229862  -> 1.502299
  coverage         250.15 / 500                      = 0.5003
  clicks cover     (100.10 + 200 + 0) / 500          = 0.6002

  Search return    300.30 / 100.10 = 3, for 100.10 / 300.10 = 0.33355548 of its spend

The 31 days before: spend 250. March 2025: spend 400.
"""

import pytest

from app.core.jobs import run_all
from tests.helpers import sales_csv

HEADER = "Date,Channel,Campaign,Spend,Clicks,Attributed revenue"
SPEND = "\n".join(
    [
        HEADER,
        "2025-02-20,Search,Brand,10,1,10",
        "2025-03-10,Search,Brand,400,45,800",
        "2026-02-10,Search,Brand,250,40,500",
        "2026-03-01,Search,Brand,100.10,50,300.30",
        "2026-03-15,Search,Brand,200,30,",
        "2026-03-31,Social,,150.05,,0",
        "2026-03-10,Print,,49.85,,",
        "2026-03-31,Email,,0,10,75.50",
    ]
)
MARCH = {"preset": "custom", "start": "2026-03-01", "end": "2026-03-31"}
KEYS = ["spend", "clicks", "attributed_revenue", "return_on_ad_spend"]
NO_REVENUE = "None of this spend has attributed revenue recorded. Add it to your Marketing upload."


def summary(person, company, status=200, **params):
    params.setdefault("preset", "all")
    return person.get(f"/organisations/{company}/metrics/marketing/summary", status, **params)


def figures(person, company, **params):
    return {item["key"]: item for item in summary(person, company, **params)["figures"]}


def channels(person, company, **params):
    params.setdefault("preset", "all")
    return person.get(f"/organisations/{company}/metrics/marketing/channels", **params)


@pytest.fixture
def ads(asha, shop) -> str:
    asha.import_file(shop, "marketing", SPEND, "ads.csv")
    return shop


def test_every_figure(asha, ads):
    found = figures(asha, ads, **MARCH)
    assert list(found) == KEYS
    assert [found[key]["value"] for key in KEYS] == ["500", "90", "375.8", "1.502299"]
    assert [found[key]["coverage"] for key in KEYS] == [None, "0.6002", "0.5003", "0.5003"]
    assert [found[key]["unit"] for key in KEYS] == ["money", "count", "money", "multiple"]
    assert found["return_on_ad_spend"]["coverage_of"] == "spend"
    assert found["return_on_ad_spend"]["currency"] is None


def test_where_every_figure_comes_from(asha, ads):
    found = figures(asha, ads, **MARCH)
    origin = {key: found[key]["provenance"] for key in KEYS}
    assert {key: item["records_used"] for key, item in origin.items()} == {
        "spend": 5,
        "clicks": 3,
        "attributed_revenue": 3,
        "return_on_ad_spend": 3,
    }
    assert origin["spend"]["excluded"] == []
    assert origin["clicks"]["excluded"] == [{"reason": "Rows with no clicks", "count": 2}]
    without = [{"reason": "Rows with no attributed revenue", "count": 2}]
    assert origin["attributed_revenue"]["excluded"] == without
    assert origin["return_on_ad_spend"]["excluded"] == without
    for item in origin.values():
        assert item["record_name"] == "marketing rows"
        assert [upload["filename"] for upload in item["uploads"]] == ["ads.csv"]
        assert item["period"] == {"start": "2026-03-01", "end": "2026-03-31"}


def test_every_channel(asha, ads):
    found = channels(asha, ads, **MARCH)
    assert (found["total"], found["reason"], found["currency"]) == (4, None, "INR")
    assert found["provenance"]["records_used"] == 5
    names = [
        "channel",
        "spend",
        "share",
        "clicks",
        "clicks_complete",
        "attributed_revenue",
        "revenue_complete",
        "return_on_ad_spend",
        "coverage",
    ]
    rows = [[row[name] for name in names] for row in found["channels"]]
    assert rows == [
        ["Search", "300.1", "0.6002", "80", True, "300.3", False, "3", "0.333555"],
        ["Social", "150.05", "0.3001", None, False, "0", True, "0", None],
        ["Print", "49.85", "0.0997", None, False, None, False, None, None],
        # Free, so there is nothing to divide by.
        ["Email", "0", "0", "10", True, "75.5", True, None, None],
    ]


def test_no_return_anywhere_without_attributed_revenue(asha, shop):
    asha.import_file(
        shop,
        "marketing",
        "Date,Channel,Spend,Clicks\n2026-01-01,Search,500,20\n2026-01-02,TV,90,\n",
    )
    found = figures(asha, shop)
    assert (found["spend"]["value"], found["clicks"]["value"]) == ("590", "20")
    for key in ("attributed_revenue", "return_on_ad_spend"):
        assert found[key]["value"] is None
        assert found[key]["reason"] == NO_REVENUE
        assert found[key]["needs_upload"] == "marketing"
        assert found[key]["coverage"] is None
        assert found[key]["comparisons"] == []
        assert found[key]["provenance"]["records_used"] == 0
    for row in channels(asha, shop)["channels"]:
        assert row["attributed_revenue"] is None
        assert row["return_on_ad_spend"] is None
        assert row["coverage"] is None


def test_no_clicks(asha, shop):
    asha.import_file(shop, "marketing", "Date,Channel,Spend\n2026-01-01,TV,500\n")
    clicks = figures(asha, shop)["clicks"]
    assert clicks["value"] is None
    assert clicks["reason"] == (
        "None of this spend has clicks recorded. Add them to your Marketing upload."
    )


def test_a_free_channel_has_no_return(asha, shop):
    asha.import_file(shop, "marketing", f"{HEADER}\n2026-01-01,Email,,0,9,120\n")
    found = figures(asha, shop)
    assert found["attributed_revenue"]["value"] == "120"
    assert found["return_on_ad_spend"]["value"] is None
    assert found["return_on_ad_spend"]["reason"] == (
        "Nothing was spent where revenue is recorded, so there is no return to work out."
    )
    assert found["return_on_ad_spend"]["needs_upload"] is None
    assert channels(asha, shop)["channels"][0]["share"] is None


def test_refunds_can_make_the_return_negative(asha, shop):
    asha.import_file(shop, "marketing", f"{HEADER}\n2026-01-01,Search,,100,9,-25\n")
    assert figures(asha, shop)["return_on_ad_spend"]["value"] == "-0.25"


def test_changes(asha, ads):
    found = figures(asha, ads, **MARCH)
    before, last_year = found["spend"]["comparisons"]
    assert (before["value"], before["change"], before["change_unit"]) == ("250", "1", "ratio")
    assert (last_year["value"], last_year["change"]) == ("400", "0.25")
    # Two of the March rows have no clicks or revenue, so a change could be
    # nothing more than cells that were left empty.
    for key, name in (("clicks", "clicks"), ("return_on_ad_spend", "attributed revenue")):
        for item in found[key]["comparisons"]:
            assert item["change"] is None
            assert item["reason"] == (
                f"Some spend has no {name} recorded, so the two periods are not comparable."
            )


def test_the_change_of_a_return(asha, ads):
    # 500 / 250 = 2 against 800 / 400 = 2 a year earlier; 10 / 10 = 1 before that.
    found = figures(asha, ads, preset="custom", start="2025-03-10", end="2025-03-10")
    assert [item["reason"] for item in found["return_on_ad_spend"]["comparisons"]] == [
        "There is nothing to compare with in that period.",
        "Your data starts on 20 Feb 2025, after that period begins.",
    ]
    found = figures(asha, ads, preset="custom", start="2025-03-10", end="2025-03-27")
    before = found["return_on_ad_spend"]["comparisons"][0]
    assert before["period"] == {"start": "2025-02-20", "end": "2025-03-09"}
    # Twice as much as before is a change of 1, not of 100 percentage points.
    assert (before["value"], before["change"], before["change_unit"]) == ("1", "1", "ratio")


def test_periods_end_with_the_marketing_data(asha, ads):
    found = summary(asha, ads, preset="last_30_days")
    assert found["data"] == {"start": "2025-02-20", "end": "2026-03-31"}
    assert found["period"] == {"start": "2026-03-02", "end": "2026-03-31"}
    summary(asha, ads, 422, preset="custom", start="2026-03-31", end="2026-03-01")


def test_nothing_uploaded(asha, shop):
    found = summary(asha, shop)
    assert (found["data"], found["period"]) == (None, None)
    assert [item["key"] for item in found["figures"]] == KEYS
    for item in found["figures"]:
        assert item["value"] is None
        assert item["reason"] == "Upload your marketing spend to see this."
        assert item["needs_upload"] == "marketing"
    table = channels(asha, shop)
    assert (table["channels"], table["total"]) == ([], 0)
    assert table["reason"] == "Upload your marketing spend to see this."


def test_nothing_spent_in_the_period(asha, ads):
    quiet = {"preset": "custom", "start": "2025-06-01", "end": "2025-06-30"}
    for item in figures(asha, ads, **quiet).values():
        assert item["value"] is None
        assert item["reason"] == "There is no marketing in your files for this period."
        assert item["needs_upload"] is None
    table = channels(asha, ads, **quiet)
    assert table["reason"] == "There is no marketing in your files for this period."


def test_another_currency_is_left_out_and_counted(asha, shop):
    dollars = f"{HEADER}\n2026-01-05,Affiliates,,70,7,700\n2026-01-06,Affiliates,,70,7,700\n"
    asha.import_file(shop, "marketing", dollars, "dollars.csv", currency="USD")
    found = summary(asha, shop)
    assert found["data"] is None
    assert {item["reason"] for item in found["figures"]} == {
        "None of your marketing spend is in INR."
    }
    assert {item["needs_upload"] for item in found["figures"]} == {None}

    rupees = f"{HEADER}\n2026-01-05,Search,,100,10,200\n2026-01-31,Search,,100,10,200\n"
    asha.import_file(shop, "marketing", rupees, "rupees.csv", currency="INR")
    spend = figures(asha, shop)["spend"]
    assert spend["value"] == "200"
    assert spend["provenance"]["excluded"] == [
        {"reason": "Rows in a currency other than INR", "count": 2}
    ]
    assert [item["filename"] for item in spend["provenance"]["uploads"]] == ["rupees.csv"]
    assert [row["channel"] for row in channels(asha, shop)["channels"]] == ["Search"]


def test_channels_come_in_pages(asha, ads):
    page = channels(asha, ads, **MARCH, limit=2, offset=1)
    assert [row["channel"] for row in page["channels"]] == ["Social", "Print"]
    assert page["total"] == 4
    past = channels(asha, ads, **MARCH, limit=2, offset=10)
    assert (past["channels"], past["total"], past["reason"]) == ([], 4, None)


def test_skipped_rows_are_counted(asha, shop):
    content = f"{HEADER}\n2026-01-05,Search,,100,10,200\nyesterday,Search,,100,10,200\n"
    asha.import_file(shop, "marketing", content, skip_rejected=True)
    assert figures(asha, shop)["spend"]["provenance"]["excluded"] == [
        {"reason": "Rows skipped when these files were imported (any date)", "count": 1}
    ]


@pytest.mark.parametrize(
    ("last_order", "amount", "more_than"),
    [
        ("2026-03-31", "75.79", "375.79"),  # the files credit 375.80
        ("2026-03-31", "75.80", None),
        # Orders end before the period does, so some may still be missing.
        ("2026-03-30", "1", None),
    ],
)
def test_more_credited_than_sold(asha, ads, last_order, amount, more_than):
    assert summary(asha, ads, **MARCH)["sold"] is None
    asha.import_file(
        ads,
        "sales",
        sales_csv(
            "A1,1,TEA,2026-02-01,1,900",
            "A2,1,TEA,2026-03-01,1,300",
            f"A3,1,TEA,{last_order},1,{amount}",
        ),
    )
    assert summary(asha, ads, **MARCH)["sold"] == more_than


def test_no_warning_while_some_orders_are_not_counted(asha, ads):
    """The orders left out could be what the ads brought in."""
    ours = sales_csv("A1,1,TEA,2026-02-01,1,900", "A2,1,TEA,2026-03-31,1,60")
    first = asha.import_file(ads, "sales", ours)
    assert summary(asha, ads, **MARCH)["sold"] == "60"
    asha.import_file(ads, "sales", sales_csv("U1,1,TEA,2026-03-05,1,400"), currency="USD")
    assert summary(asha, ads, **MARCH)["sold"] is None

    # Outside the period they make no difference.
    late_march = {"preset": "custom", "start": "2026-03-06", "end": "2026-03-31"}
    assert summary(asha, ads, **late_march)["sold"] == "60"
    asha.undo(ads, first)
    asha.import_file(
        ads, "sales", ours + "A3,1,TEA,2026-03-04,1,lots\n", "more.csv", skip_rejected=True
    )
    assert summary(asha, ads, **late_march)["sold"] is None


def test_the_demo_does_not_credit_more_than_it_sold(asha):
    company = asha.send("POST", "/demo-company", 201)["id"]
    run_all()
    for preset in ("all", "last_12_months", "last_90_days", "last_30_days"):
        assert summary(asha, company, preset=preset)["sold"] is None
