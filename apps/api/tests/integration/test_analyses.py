"""When analyses run, whose results are shown, and what the API refuses."""

import random
import sys
import threading
from datetime import date, timedelta

import pytest

from app import worker
from app.analytics import review_themes, runs
from app.core.jobs import MAIN, next_lane, run_all, run_next
from tests.helpers import check_body, sales_csv

TODAY = date.today()


def reviews_csv(count=60, text="The handle broke", rating=1, product="MUG"):
    rows = [f"{product},{rating},2026-01-{1 + n % 28:02d},{text} {n}" for n in range(count)]
    return "Product ID,Rating,Date,Review text\n" + "\n".join(rows) + "\n"


def subscriptions_csv(count=700, seed=5):
    """Monthly subscribers often leave, yearly ones hardly ever."""
    rng = random.Random(seed)
    rows = []
    for number in range(count):
        joined = TODAY - timedelta(days=rng.randrange(1, 600))
        plan = rng.choice(["Monthly", "Yearly"])
        left, day = "", joined
        while (day := day + timedelta(days=30)) <= TODAY and not left:
            left = day.isoformat() if rng.random() < (0.2 if plan == "Monthly" else 0.01) else ""
        rows.append(f"C{number:04d},{joined.isoformat()},{left},{plan},490")
    return "Customer ID,Start date,End date,Plan,Price\n" + "\n".join(rows) + "\n"


def reviews(person, company, status=200):
    return person.get(f"/organisations/{company}/analyses/reviews", status)


def churn(person, company, **params):
    return person.get(f"/organisations/{company}/analyses/churn-risk", **params)


MONDAY = date(2025, 1, 6)


def weekly_sales(count, skip=(), extra=()):
    """An order every Monday and every Sunday, so every week is a full one."""
    return sales_csv(
        *(
            f"O{week}-{day},1,TEA,{MONDAY + timedelta(weeks=week, days=day)},1,"
            f"{900 + 37 * week % 200}.{10 + day}"
            for week in range(count)
            for day in (0, 6)
            if week not in skip
        ),
        *extra,
    )


def forecast(person, company, status=200):
    return person.get(f"/organisations/{company}/analyses/forecast", status)


def confirm(person, company, dataset, content):
    """Up to the point where the import is stored but its analysis still waits."""
    checked = person.check(company, person.upload(company, dataset, content))
    path = f"/organisations/{company}/uploads/{checked['id']}"
    person.send("POST", f"{path}/commit", json={"skip_rejected": False})
    assert run_next()
    assert person.get(path)["status"] == "committed"
    return checked


def ask_check(person, company):
    """The check of another file waits behind the analysis."""
    file = person.upload(company, "products", "Product ID,Name\nMUG,Stoneware mug\n")
    path = f"/organisations/{company}/uploads/{file['id']}"
    person.send("POST", f"{path}/check", json=check_body(file))
    return path


def test_no_data_says_what_to_upload(asha, shop):
    found = reviews(asha, shop)
    assert (found["state"], found["needs_upload"]) == ("no_data", "reviews")
    found = churn(asha, shop)
    assert (found["state"], found["needs_upload"]) == ("no_data", "subscriptions")
    found = forecast(asha, shop)
    assert (found["state"], found["needs_upload"]) == ("no_data", "sales")
    assert found["reason"] == "Upload your sales to see a forecast."
    asha.send("POST", f"/organisations/{shop}/analyses/churn_risk/start", 409)


def test_reviews_are_analysed_after_an_import(asha, shop):
    asha.import_file(shop, "products", "Product ID,Name\nMUG,Stoneware mug\n")
    confirm(asha, shop, "reviews", reviews_csv())
    waiting = reviews(asha, shop)
    assert (waiting["state"], waiting["unhappy_themes"]) == ("waiting", [])
    run_all()
    found = reviews(asha, shop)
    assert (found["state"], found["reason"], found["unhappy"]) == ("ready", None, 60)
    assert found["provenance"]["records_used"] == 60
    assert found["provenance"]["period"] == {"start": "2026-01-01", "end": "2026-01-28"}
    assert [upload["filename"] for upload in found["provenance"]["uploads"]] == ["file.csv"]
    assert found["products"][0]["name"] == "Stoneware mug"
    assert (found["happy_share"], found["unhappy_share"]) == ("0", "1")
    # An owner can press "Try again" twice, but a finished run is not repeated.
    again = asha.send("POST", f"/organisations/{shop}/analyses/review_themes/start")
    assert again == {"state": "ready"}
    assert run_all() == 0


def test_the_worker_analyses_in_a_process_that_ends(asha, shop, monkeypatch):
    """The large libraries would stay in the worker, and leave no memory for imports."""

    def analyse(*_):
        raise AssertionError("This is the process of the worker.")

    monkeypatch.setattr(runs, "_analyse", analyse)
    confirm(asha, shop, "reviews", reviews_csv())
    stop = threading.Event()
    assert worker.oldest(stop) is True
    found = reviews(asha, shop)
    assert (found["state"], found["unhappy"]) == ("ready", 60)
    assert worker.oldest(stop) is False


def test_an_analysis_that_needs_too_much_memory_says_so(asha, shop, monkeypatch):
    def too_big(*_):
        raise MemoryError

    confirm(asha, shop, "reviews", reviews_csv())
    monkeypatch.setattr(runs, "_analyse", too_big)
    assert run_next(runs.LANE)
    # Smaller files would not help here, unlike with an import.
    assert reviews(asha, shop)["reason"] == "This is too much data for the memory of this server."


def test_the_oldest_job_is_next(asha, shop):
    """A report goes behind the analyses that it waits for."""
    confirm(asha, shop, "reviews", reviews_csv())
    ask_check(asha, shop)
    assert next_lane(MAIN, runs.LANE) == runs.LANE
    assert next_lane(MAIN) == MAIN
    assert run_next(runs.LANE)
    assert next_lane(MAIN, runs.LANE) == MAIN
    assert run_next()
    assert next_lane(MAIN, runs.LANE) is None


def test_analyses_that_break_down_do_not_hold_up_an_import(asha, shop, monkeypatch):
    confirm(asha, shop, "reviews", reviews_csv())
    path = ask_check(asha, shop)
    monkeypatch.setattr(worker, "ANALYSES", [sys.executable, "-c", "raise SystemExit(3)"])
    monkeypatch.setattr(worker, "AFTER_A_BREAKDOWN", 0)
    assert worker.oldest(threading.Event()) is True
    assert asha.get(path)["status"] == "ready"
    assert reviews(asha, shop)["state"] == "waiting"


def test_too_few_reviews(asha, shop):
    asha.import_file(shop, "reviews", reviews_csv(49))
    found = reviews(asha, shop)
    assert found["reason"] == "Themes need 50 reviews. Your data has 49."
    assert found["unhappy_themes"] == found["products"] == []


def listed(person, company, status=200, **params):
    return person.get(f"/organisations/{company}/analyses/reviews/list", status, **params)


MIXED_REVIEWS = (
    "Product ID,Rating,Date,Review text\n"
    + "\n".join(f"MUG,1,2026-01-{1 + n % 28:02d},The handle broke {n}" for n in range(40))
    + "\n"
    + "\n".join(f"CUP,5,2026-02-{1 + n % 28:02d},A lovely cup {n}" for n in range(20))
    + "\nCUP,,2026-03-01,This is great and I love it\nCUP,,,100% cotton_bag\n"
)


def test_single_reviews_with_their_mood(asha, ben, shop):
    asha.add_member(shop, ben, "viewer")
    asha.import_file(shop, "products", "Product ID,Name\nMUG,Stoneware mug\n")
    asha.import_file(shop, "reviews", MIXED_REVIEWS)
    found = listed(ben, shop, limit=5)
    assert (found["state"], found["total"], len(found["reviews"])) == ("ready", 62, 5)
    assert found["reviews"][0] == {
        "product": "CUP",
        "name": None,
        "text": "This is great and I love it",
        "cut": False,
        "rating": None,
        "scale": None,
        "day": "2026-03-01",
        "mood": "happy",
        "from_words": True,
    }
    unhappy = listed(ben, shop, mood="unhappy", limit=100)
    assert unhappy["total"] == 40
    assert {(item["mood"], item["name"]) for item in unhappy["reviews"]} == {
        ("unhappy", "Stoneware mug")
    }
    assert unhappy["reviews"][0]["rating"] == "1"
    assert unhappy["reviews"][0]["scale"] == 5
    assert listed(ben, shop, mood="not_judged")["total"] == 1
    assert listed(ben, shop, product="CUP", mood="happy")["total"] == 21
    # What somebody types is text, also when the database reads it as a pattern.
    assert listed(ben, shop, search="100%")["total"] == 1
    assert listed(ben, shop, search="n_b")["total"] == 1
    assert listed(ben, shop, search="LOVELY")["total"] == 20
    last = listed(ben, shop, limit=5, offset=60)["reviews"]
    assert (len(last), last[-1]["day"]) == (2, None)


def test_single_reviews_count_by_month_as_the_summary_does(asha, shop):
    asha.import_file(shop, "reviews", MIXED_REVIEWS)
    months = reviews(asha, shop)["months"]
    assert [(item["month"], item["happy"], item["unhappy"]) for item in months] == [
        ("2026-01-01", 0, 40),
        ("2026-02-01", 20, 0),
        ("2026-03-01", 1, 0),
    ]


def test_no_single_reviews_before_they_were_read(asha, shop):
    assert listed(asha, shop)["state"] == "no_data"
    confirm(asha, shop, "reviews", reviews_csv())
    waiting = listed(asha, shop)
    assert (waiting["state"], waiting["total"], waiting["reviews"]) == ("waiting", 0, [])


def test_ratings_on_an_unclear_scale_are_reported_as_left_out(asha, shop):
    asha.import_file(shop, "reviews", reviews_csv(60, rating=85))
    found = reviews(asha, shop)
    left_out = {item["reason"]: item["count"] for item in found["provenance"]["excluded"]}
    assert list(left_out.values()) == [60]
    assert (found["rated"], found["unclear_ratings"]) == (0, 60)


def test_a_result_never_outlives_its_data(asha, shop):
    first = asha.import_file(shop, "reviews", reviews_csv(60))
    second = asha.import_file(shop, "reviews", reviews_csv(60, "The lid leaks", product="POT"))
    assert reviews(asha, shop)["reviews"] == 120
    asha.undo(shop, second)
    waiting = reviews(asha, shop)
    assert (waiting["state"], waiting["reviews"]) == ("waiting", 0)
    run_all()
    assert reviews(asha, shop)["reviews"] == 60
    asha.undo(shop, first)
    assert reviews(asha, shop)["state"] == "no_data"


def test_undo_while_the_analysis_waits(asha, shop):
    asha.undo(shop, confirm(asha, shop, "reviews", reviews_csv()))
    run_all()
    assert reviews(asha, shop)["state"] == "no_data"


def test_undo_while_the_analysis_runs(asha, shop, monkeypatch, owner_sql):
    upload = confirm(asha, shop, "reviews", reviews_csv())
    analyse = review_themes.analyse

    def undo_meanwhile(session, organisation):
        found = analyse(session, organisation)
        asha.undo(shop, upload)
        return found

    monkeypatch.setattr(review_themes, "analyse", undo_meanwhile)
    run_all()
    assert reviews(asha, shop)["state"] == "no_data"
    assert owner_sql.execute("select count(*) from analysis_run").fetchone() == (0,)


def test_a_failed_analysis_can_be_started_again(asha, ben, shop, monkeypatch):
    asha.add_member(shop, ben, "viewer")
    analyse = review_themes.analyse

    def broken(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(review_themes, "analyse", broken)
    imported = asha.import_file(shop, "reviews", reviews_csv())
    assert imported["status"] == "committed"
    found = reviews(asha, shop)
    assert found["state"] == "failed"
    assert found["reason"]
    assert "secret" not in str(found)

    monkeypatch.setattr(review_themes, "analyse", analyse)
    path = f"/organisations/{shop}/analyses/review_themes/start"
    ben.send("POST", path, 403)
    assert asha.send("POST", path) == {"state": "waiting"}
    run_all()
    assert reviews(asha, shop)["state"] == "ready"


def test_an_older_method_is_worked_out_again(asha, shop, monkeypatch):
    asha.import_file(shop, "reviews", reviews_csv())
    newer = runs._Analysis(needs="reviews", version=99)
    monkeypatch.setitem(runs.ANALYSES, "review_themes", newer)
    assert reviews(asha, shop)["state"] == "not_started"


def test_who_may_cancel_next(asha, shop):
    asha.import_file(shop, "subscriptions", subscriptions_csv())
    found = churn(asha, shop, limit=5)
    assert (found["state"], found["reason"]) == ("ready", None)
    assert found["test"]["better_than_random"] is True
    assert found["test"]["found"] > float(found["test"]["found_at_random"])
    assert len(found["customers"]) == 5 < found["total"]
    first = found["customers"][0]
    assert "On the Monthly plan." in first["reasons"]
    page = churn(asha, shop, limit=5, offset=5)
    assert first["customer_id"] not in {item["customer_id"] for item in page["customers"]}

    one = asha.get(f"/organisations/{shop}/customers/customer", customer_id=first["customer_id"])
    assert one["risk"]["reasons"] == first["reasons"]
    assert one["suggestion"]["title"] == "Talk to them before they cancel"


def test_subscribers_by_how_likely_they_are_to_cancel(asha, shop):
    asha.import_file(shop, "subscriptions", subscriptions_csv())
    tenth = churn(asha, shop, limit=100)
    found = churn(asha, shop, level="all", limit=100)
    assert found["customers"][: tenth["total"]] == tenth["customers"][: len(found["customers"])]
    levels = {item["level"]: item for item in found["levels"]}
    assert [item["level"] for item in found["levels"]] == ["high", "medium", "low"]
    assert [item["at_least"] for item in found["levels"]] == ["0.5", "0.2", "0"]
    assert sum(item["subscribers"] for item in found["levels"]) == found["predicted"]
    assert sum(item["subscribers"] for item in found["spread"]) == found["predicted"]
    assert (found["spread"][0]["start"], found["spread"][-1]["end"]) == ("0", "1")
    assert sum(item["tested"] for item in found["levels"]) == found["test"]["subscribers"]

    some = churn(asha, shop, level="medium", limit=100)
    assert some["total"] == levels["medium"]["subscribers"] > 0
    assert all(0.2 <= float(item["chance"]) < 0.5 for item in some["customers"])
    asha.get(f"/organisations/{shop}/analyses/churn-risk", 422, level="huge")


def test_too_few_subscribers(asha, shop):
    asha.import_file(shop, "subscriptions", subscriptions_csv(100))
    found = churn(asha, shop)
    assert found["reason"].startswith("This needs 500 subscribers and 50 ended subscriptions.")
    assert (found["test"], found["customers"]) == (None, [])


def few_customers(count=20):
    return sales_csv(
        *(f"O{n},1,TEA,2026-01-{1 + n:02d},1,{100 + n},C{n}" for n in range(count)),
        header="Order ID,Line number,Product ID,Order date,Quantity,Line amount,Customer ID",
    )


def test_a_segment_is_not_everybody_when_there_are_too_few_customers(asha, shop):
    asha.import_file(shop, "sales", few_customers())
    path = f"/organisations/{shop}/customers/list"
    assert asha.get(path, preset="all")["total"] == 20
    found = asha.get(path, preset="all", segment="best")
    assert (found["total"], found["customers"]) == (0, [])
    assert found["reason"].startswith("Segments need 100 customers")


@pytest.mark.parametrize(
    ("start", "end"),
    [("0202-01-01", "2026-12-31"), ("2026-01-01", "9999-12-31"), ("0001-01-01", "0001-01-02")],
)
def test_a_mistyped_year_is_an_answer_and_not_a_crash(start, end, asha, shop):
    asha.import_file(shop, "sales", few_customers())
    dates = {"preset": "custom", "start": start, "end": end}
    for path in (
        "metrics/summary",
        "metrics/over-time",
        "metrics/breakdown/product",
        "metrics/orders",
        "metrics/attention",
        "customers/summary",
        "customers/segments",
        "customers/list",
        "customers/lapsing",
        "customers/cohorts",
        "analyses/pairs",
    ):
        found = asha.request("GET", f"/organisations/{shop}/{path}", params=dates)
        assert found.status_code == 422, path
        assert "1970" in found.json()["detail"]


def test_a_forecast_from_the_figures_on_sales(asha, ben, shop):
    asha.add_member(shop, ben, "viewer")
    confirm(asha, shop, "sales", weekly_sales(28))
    waiting = forecast(asha, shop)
    assert (waiting["state"], waiting["history"], waiting["weeks"]) == ("waiting", [], [])
    run_all()
    found = forecast(ben, shop)
    assert (found["state"], found["reason"], found["currency"]) == ("ready", None, "INR")
    on_sales = asha.get(f"/organisations/{shop}/metrics/over-time", preset="all")
    assert on_sales["grain"] == "week"
    assert found["history"] == [
        {key: bucket[key] for key in ("start", "end", "revenue")} for bucket in on_sales["buckets"]
    ]
    assert len(found["weeks"]) == 4
    assert found["weeks"][0]["start"] == (MONDAY + timedelta(weeks=28)).isoformat()
    assert len(found["test"]["rounds"]) == 10
    assert {item["key"] for item in found["test"]["methods"]} >= {"last_week", "average"}
    source = found["provenance"]
    assert (source["records_used"], source["record_name"]) == (28, "full weeks of sales")
    last = MONDAY + timedelta(weeks=28, days=-1)
    assert source["period"] == {"start": MONDAY.isoformat(), "end": last.isoformat()}
    assert [upload["filename"] for upload in source["uploads"]] == ["file.csv"]
    assert source["excluded"] == []


@pytest.mark.parametrize(
    ("days", "possible"),
    [
        (1, ["day"]),
        (20, ["day", "week"]),
        (100, ["day", "week", "month"]),
        (365, ["week", "month"]),
        (1500, ["month"]),
    ],
)
def test_revenue_by_the_chosen_step(days, possible, asha, shop):
    first = date(2022, 1, 1)
    last = first + timedelta(days=days - 1)
    asha.import_file(shop, "sales", sales_csv(f"A,1,TEA,{first},1,70", f"B,1,TEA,{last},1,80"))
    path = f"/organisations/{shop}/metrics/over-time"
    usual = asha.get(path, preset="all")
    assert usual["grains"] == possible
    assert usual["grain"] in possible
    for grain in ("day", "week", "month"):
        found = asha.get(path, preset="all", grain=grain)
        # A step that would give hundreds of points is not drawn.
        assert found["grain"] == (grain if grain in possible else usual["grain"])
        assert sum(float(bucket["revenue"]) for bucket in found["buckets"]) == 150
        assert len(found["buckets"]) <= 130
    asha.get(path, 422, preset="all", grain="hour")


def test_what_a_forecast_leaves_out(asha, shop):
    """The 13th week of a year is missing, and three more, and the last is not over."""
    tuesday = MONDAY + timedelta(weeks=50, days=1)
    content = weekly_sales(50, skip=range(12, 16), extra=[f"LAST,1,TEA,{tuesday},1,5"])
    asha.import_file(shop, "sales", content)
    dollars = sales_csv(f"D1,1,TEA,{MONDAY},1,70", f"D2,1,TEA,{MONDAY},1,80")
    asha.import_file(shop, "sales", dollars, currency="USD")
    found = forecast(asha, shop)
    assert (len(found["history"]), found["partial_weeks"]) == (34, 1)
    assert found["gap"] == {
        "start": (MONDAY + timedelta(weeks=12)).isoformat(),
        "end": (MONDAY + timedelta(weeks=16, days=-1)).isoformat(),
        "weeks_before": 12,
    }
    left_out = {item["reason"]: item["count"] for item in found["provenance"]["excluded"]}
    assert left_out == {
        "Order lines in a currency other than INR": 2,
        "Weeks that your data covers only in part": 1,
        "Weeks before a gap without orders": 12,
    }


def shop_days(first, last, closed):
    days = (first + timedelta(days=n) for n in range((last - first).days + 1))
    return sales_csv(*(f"O{day},1,TEA,{day},1,900" for day in days if day.weekday() not in closed))


def test_a_shop_that_is_closed_on_sundays_has_full_weeks(asha, shop):
    """Its data ends on a Saturday, and that week is over."""
    saturday = MONDAY + timedelta(weeks=26, days=-2)
    asha.import_file(shop, "sales", shop_days(MONDAY, saturday, closed={6}))
    found = forecast(asha, shop)
    assert (len(found["history"]), found["partial_weeks"], found["reason"]) == (26, 0, None)
    assert found["weeks"][0]["start"] == (MONDAY + timedelta(weeks=26)).isoformat()


def test_a_shop_that_is_closed_on_mondays_has_full_weeks(asha, shop):
    sunday = MONDAY + timedelta(weeks=26, days=-1)
    asha.import_file(shop, "sales", shop_days(MONDAY, sunday, closed={0}))
    found = forecast(asha, shop)
    assert (len(found["history"]), found["partial_weeks"]) == (26, 0)
    assert found["history"][0]["start"] == MONDAY.isoformat()


def test_a_week_is_not_full_while_a_selling_day_is_missing(asha, shop):
    friday = MONDAY + timedelta(weeks=26, days=-3)
    asha.import_file(shop, "sales", shop_days(MONDAY, friday, closed={6}))
    found = forecast(asha, shop)
    assert (len(found["history"]), found["partial_weeks"]) == (25, 1)


def test_a_forecast_when_all_sales_are_in_another_currency(asha, shop):
    asha.import_file(shop, "sales", weekly_sales(30), currency="USD")
    found = forecast(asha, shop)
    assert found["reason"] == "None of your orders counts as a sale in INR."
    assert found["provenance"]["excluded"] == [
        {"reason": "Order lines in a currency other than INR", "count": 60}
    ]


def test_too_few_weeks_for_a_forecast(asha, shop):
    asha.import_file(shop, "sales", weekly_sales(25))
    found = forecast(asha, shop)
    assert found["state"] == "ready"
    assert found["reason"] == "A forecast needs 26 full weeks of sales in a row. Yours have 25."
    assert (found["weeks"], found["total"], found["test"]) == ([], None, None)
    assert len(found["history"]) == 25


def test_a_forecast_never_outlives_its_sales(asha, shop):
    asha.import_file(shop, "sales", weekly_sales(26))
    more = asha.import_file(shop, "sales", weekly_sales(30))
    assert len(forecast(asha, shop)["history"]) == 30
    asha.undo(shop, more)
    assert forecast(asha, shop)["state"] == "waiting"
    run_all()
    assert len(forecast(asha, shop)["history"]) == 26
