"""When analyses run, whose results are shown, and what the API refuses."""

import random
from datetime import date, timedelta

import pytest

from app.analytics import review_themes, runs
from app.core.jobs import run_all, run_next
from tests.helpers import sales_csv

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


def confirm(person, company, dataset, content):
    """Up to the point where the import is stored but its analysis still waits."""
    checked = person.check(company, person.upload(company, dataset, content))
    path = f"/organisations/{company}/uploads/{checked['id']}"
    person.send("POST", f"{path}/commit", json={"skip_rejected": False})
    assert run_next()
    assert person.get(path)["status"] == "committed"
    return checked


def test_no_data_says_what_to_upload(asha, shop):
    found = reviews(asha, shop)
    assert (found["state"], found["needs_upload"]) == ("no_data", "reviews")
    found = churn(asha, shop)
    assert (found["state"], found["needs_upload"]) == ("no_data", "subscriptions")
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
    # An owner can press "Try again" twice, but a finished run is not repeated.
    again = asha.send("POST", f"/organisations/{shop}/analyses/review_themes/start")
    assert again == {"state": "ready"}
    assert run_all() == 0


def test_too_few_reviews(asha, shop):
    asha.import_file(shop, "reviews", reviews_csv(49))
    found = reviews(asha, shop)
    assert found["reason"] == "Themes need 50 reviews. Your data has 49."
    assert found["unhappy_themes"] == found["products"] == []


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
