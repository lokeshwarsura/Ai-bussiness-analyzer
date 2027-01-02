"""Churn risk and review themes on made-up data whose right answer is known."""

import random
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest

from app.analytics import churn_risk, review_themes
from app.analytics.churn_risk import build, predict, snapshot
from app.analytics.language import terms
from app.analytics.review_themes import summarise
from app.metrics.period import Period

END = date(2026, 6, 30)
KNOWN = Period(END - timedelta(days=700), END)


def ago(days: int) -> date:
    return END - timedelta(days=days)


# --- Churn risk ---------------------------------------------------------------


def club(leaves, count=900, seed=1):
    """People join all the time. `leaves(rng, plan, month)` is the chance of
    cancelling at the end of each 30 days."""
    rng = random.Random(seed)
    rows = []
    for number in range(count):
        joined = KNOWN.start + timedelta(days=rng.randrange(690))
        plan = rng.choice(["Monthly", "Yearly"])
        left, day, month = None, joined, 0
        while (day := day + timedelta(days=30)) <= END and left is None:
            month += 1
            left = day if rng.random() < leaves(rng, plan, month) else None
        rows.append((f"C{number:04d}", joined, left, Decimal(490), plan))
    return rows


def monthly_leaves(_, plan, __):
    return 0.2 if plan == "Monthly" else 0.01


def test_a_planted_pattern_is_found_and_tested_on_a_later_period():
    rows = club(monthly_leaves)
    found = predict(build(rows, [], None), KNOWN)
    test = found["test"]
    assert test["better_than_random"] is True

    # The same count by hand: who had a subscription 90 days ago, and has none now?
    there = [row for row in rows if row[1] <= ago(90) and (row[2] is None or row[2] >= ago(90))]
    gone = [row for row in there if row[2] and row[2] < END]
    assert (test["start"], test["end"]) == (ago(90).isoformat(), END.isoformat())
    assert (test["subscribers"], test["cancelled"]) == (len(there), len(gone))
    assert test["picked"] == -(-len(there) // 10)
    assert test["found"] > float(test["found_at_random"])

    assert {item["plan"] for item in found["customers"]} == {"Monthly"}
    assert all("On the Monthly plan." in item["reasons"] for item in found["customers"])
    running = {row[0] for row in rows if row[2] is None}
    assert {item["customer_id"] for item in found["customers"]} <= running


def test_noise_lists_nobody():
    """Luck passes the test 1 time in 20 at most, so 20 tries allow for a few."""
    useful = 0
    for seed in range(20):
        found = predict(build(club(lambda *_: 0.1, seed=seed), [], None), KNOWN)
        useful += found["test"]["better_than_random"]
        assert found["test"]["better_than_random"] or found["customers"] == []
    assert useful <= 3


def test_nothing_from_after_the_day_goes_in():
    day = ago(90)
    rows = [
        ("A", ago(300), ago(40), Decimal(10), "Monthly"),
        ("B", ago(200), None, Decimal(20), "Yearly"),
    ]
    later = [
        ("A", ago(300), None, Decimal(10), "Monthly"),
        ("B", ago(200), ago(80), Decimal(20), "Yearly"),
        ("B", ago(79), None, Decimal(99), "Other"),
        ("C", ago(10), None, Decimal(10), "Monthly"),
    ]
    bought = [("A", ago(120)), ("B", ago(95))]
    sales = Period(ago(600), END)

    def inputs(rows, bought):
        history = build(rows, bought, sales)
        seen = snapshot(history, day.toordinal())
        return [
            (history.names[who], *(str(column[at]) for column in columns))
            for columns in [[seen.tenure, seen.price, seen.plan, seen.quiet, seen.recent]]
            for at, who in enumerate(seen.customer)
        ]

    assert inputs(rows, bought) == inputs(later, [*bought, ("A", ago(5)), ("B", ago(89))])


def test_somebody_who_came_back_is_a_new_subscriber():
    rows = [
        # Left for years, then came back.
        ("A", date(2020, 1, 1), date(2020, 2, 1), None, None),
        ("A", ago(14), None, None, None),
        # Changed plan the day after the old one ended, and then during the next.
        ("B", ago(100), ago(61), None, "Monthly"),
        ("B", ago(60), ago(20), None, "Yearly"),
        ("B", ago(30), None, None, "Monthly"),
    ]
    seen = snapshot(build(rows, [], None), END.toordinal())
    assert seen.tenure.tolist() == [14, 100]


def with_purchases(rows, until, every=20, since=KNOWN.start):
    """Everybody who stays keeps buying. Those who leave stop 60 days before."""
    for who, joined, left, *_ in rows:
        day = max(joined, since)
        stop = min(left - timedelta(days=60) if left else END, until)
        while day <= stop:
            yield who, day
            day += timedelta(days=every)


def purchase_reasons(found):
    text = [reason for item in found["customers"] for reason in item["reasons"]]
    return [reason for reason in text if "urchase" in reason]


def test_a_customer_who_stops_buying_is_noticed():
    rows = club(lambda *_: 0.08)
    found = predict(
        build(rows, with_purchases(rows, END), Period(KNOWN.start - timedelta(days=400), END)),
        KNOWN,
    )
    assert found["test"]["better_than_random"] is True
    assert purchase_reasons(found)


@pytest.mark.parametrize(
    ("since", "until"),
    [
        (KNOWN.start - timedelta(days=400), ago(60)),  # last sales file is two months old
        (ago(300), END),  # sales start after the days the model learns from
    ],
)
def test_missing_sales_are_not_taken_for_customers_who_stopped_buying(since, until):
    rows = club(monthly_leaves)
    history = build(rows, with_purchases(rows, until, since=since), Period(since, until))
    found = predict(history, KNOWN)
    assert found["customers"]
    assert purchase_reasons(found) == []


def test_than_most_is_true_of_most():
    """Some pay ten times as much, so the average is far above what most pay."""
    rng = random.Random(3)
    rows = []
    for who, joined, left, _, plan in club(monthly_leaves):
        price = 4900 if plan == "Yearly" and rng.random() < 0.5 else 490
        rows.append((who, joined, left, Decimal(price), None))
    found = predict(build(rows, [], None), KNOWN)
    assert found["customers"]
    paid = {row[0]: row[3] for row in rows}
    now = [row for row in rows if row[2] is None]
    assert sum(row[3] == 490 for row in now) > len(now) / 2
    since = {row[0]: row[1] for row in now}
    for item in found["customers"]:
        mine, joined = paid[item["customer_id"]], since[item["customer_id"]]
        true = {
            "Pays less than most": sum(row[3] > mine for row in now),
            "Pays more than most": sum(row[3] < mine for row in now),
            "longer than most": sum(row[1] > joined for row in now),
            "shorter than most": sum(row[1] < joined for row in now),
        }
        for reason in item["reasons"]:
            for claim, count in true.items():
                assert claim not in reason or count > len(now) / 2, (reason, count, len(now))


def test_an_unknown_price_is_no_reason():
    rows = [
        (who, joined, left, None if number % 3 == 0 else Decimal(490 if left else 900), None)
        for number, (who, joined, left, *_) in enumerate(club(lambda *_: 0.08))
    ]
    unknown = {row[0] for row in rows if row[3] is None}
    for item in predict(build(rows, [], None), KNOWN)["customers"]:
        if item["customer_id"] in unknown:
            assert not any("Pays" in reason for reason in item["reasons"])


def test_people_with_an_end_date_are_counted_and_not_predicted():
    rows = club(monthly_leaves)
    ending = [row for row in rows if row[2] is None and row[4] == "Monthly"][:25]
    planned = [
        (*row[:2], END + timedelta(days=20), *row[3:]) if row in ending else row for row in rows
    ]
    found = predict(build(planned, [], None), KNOWN)
    last_day = sum(row[2] == END for row in rows)
    assert found["already_ending"] == 25 + last_day
    listed = {item["customer_id"] for item in found["customers"]}
    assert listed
    assert not listed & {row[0] for row in ending}


def test_early_subscribers_who_all_left_cannot_teach_anything():
    rows = [(f"P{n:03d}", ago(200), ago(150), None, None) for n in range(12)]
    rows += [(f"X{n:03d}", ago(120), ago(30) if n < 60 else None, None, None) for n in range(600)]
    found = predict(build(rows, [], None), Period(ago(200), END))
    assert found["test"] is None
    assert found["customers"] == []
    assert "stayed" in found["reason"]


def test_the_same_data_gives_the_same_answer():
    rows = club(monthly_leaves)
    assert predict(build(rows, [], None), KNOWN) == predict(build(rows, [], None), KNOWN)


def test_the_model_is_plain_numbers():
    """Results are stored as JSON, which has no numpy values."""
    found = predict(build(club(monthly_leaves), [], None), KNOWN)
    values = [*found["test"].values(), found["already_ending"]]
    assert not [value for value in values if isinstance(value, np.generic)]
    assert found["horizon_days"] == churn_risk.HORIZON


def test_every_chance_is_counted_once_in_the_spread_and_the_levels():
    rows = club(monthly_leaves)
    found = predict(build(rows, [], None), KNOWN)
    staying = sum(row[2] is None for row in rows)
    assert sum(found["spread"]) == staying
    assert len(found["spread"]) == 10
    assert sum(found["levels"].values()) == staying
    # Half of a tenth and more is high, so those bars and that level agree.
    assert found["levels"]["high"] == sum(found["spread"][5:])
    assert found["levels"]["medium"] == sum(found["spread"][2:5])
    assert found["levels"]["low"] == sum(found["spread"][:2])


def test_everybody_after_the_tenth_follows_in_the_same_order():
    found = predict(build(club(monthly_leaves), [], None), KNOWN)
    everyone = [*found["customers"], *found["others"]]
    chances = [float(item["chance"]) for item in everyone]
    assert chances == sorted(chances, reverse=True)
    assert len({item["customer_id"] for item in everyone}) == len(everyone)
    assert len(everyone) == min(churn_risk.MAX_LISTED, sum(found["spread"]))
    assert set(found["others"][0]) == set(found["customers"][0])


def test_what_became_of_each_level_in_the_test():
    found = predict(build(club(monthly_leaves), [], None), KNOWN)
    test = found["test"]
    assert list(test["levels"]) == ["high", "medium", "low"]
    assert sum(item["subscribers"] for item in test["levels"].values()) == test["subscribers"]
    assert sum(item["cancelled"] for item in test["levels"].values()) == test["cancelled"]

    def share(level):
        return test["levels"][level]["cancelled"] / test["levels"][level]["subscribers"]

    present = [level for level, item in test["levels"].items() if item["subscribers"] >= 20]
    assert len(present) >= 2
    assert [share(level) for level in present] == sorted(map(share, present), reverse=True)


@pytest.mark.parametrize(
    ("chance", "level"),
    [
        (1, "high"),
        (0.5, "high"),
        (0.495001, "high"),
        (0.49, "medium"),
        (0.2, "medium"),
        (0.194, "low"),
        (0, "low"),
    ],
)
def test_a_level_follows_the_chance_that_is_shown(chance, level):
    assert churn_risk.level_of(f"{chance:.2f}") == level


# --- Reviews --------------------------------------------------------------------


def review(text, rating=None, upload=1, product="MUG", day=None):
    return product, text, None if rating is None else Decimal(rating), day, upload


def moods(*rows):
    found = summarise(list(rows))
    return tuple(found[mood] for mood in ("happy", "mixed", "unhappy", "not_judged"))


@pytest.mark.parametrize(
    ("top", "happy", "mixed", "unhappy"),
    [(5, ["5", "4", "3.5"], ["3", "2.5"], ["2", "1"]), (10, ["10", "7"], ["6", "5"], ["4", "1"])],
)
def test_ratings_out_of_5_and_10(top, happy, mixed, unhappy):
    rows = [review("Mug", rating) for rating in [*happy, *mixed, *unhappy]]
    assert moods(*rows) == (len(happy), len(mixed), len(unhappy), 0)
    assert summarise(rows)["rating_scale"] == top


def test_each_file_has_its_own_scale():
    rows = [review("Mug", 4, upload=1)] * 60 + [review("Mug", 9, upload=2), review("Mug", 2, 2)]
    assert moods(*rows) == (61, 0, 1, 0)
    # Out of 5: sixty times 4, once 4.5 and once 1. Together 245.5 / 62 = 3.96
    found = summarise(rows)
    assert found["rating_scale"] == 5
    assert found["products"][0]["average_rating"] == "3.96"


def test_says_how_many_products_there_are_when_not_all_are_kept(monkeypatch):
    monkeypatch.setattr(review_themes, "MAX_PRODUCTS", 2)
    found = summarise([review("Lovely", 5, product=name) for name in ("MUG", "CUP", "BOWL")])
    assert (len(found["products"]), found["reviewed_products"]) == (2, 3)


def test_a_rating_whose_scale_is_unclear_is_not_used():
    """Three ratings up to 5, in a company that also rates out of 10."""
    rows = [review("Mug", 9, upload=1)] * 30 + [review("Mug", 4, upload=2)] * 3
    assert moods(*rows) == (30, 0, 0, 3)
    assert summarise(rows)["unclear_ratings"] == 3
    percent = [review("Mug", 85, upload=1)] * 30
    assert moods(*percent) == (0, 0, 0, 30)


@pytest.mark.parametrize(
    "text",
    [
        "Die Lieferung war schnell",
        "Das Produkt war gut",
        "Muy bueno, no hay problema",
        "Bahut accha hai, koi problem nahi",
        "बहुत अच्छा, no problem",
    ],
)
def test_other_languages_are_not_judged_by_english_words(text):
    english = [review("I love this mug, it is great")] * 5
    assert moods(*english, review(text)) == (5, 0, 0, 1)


def test_a_text_without_small_words_is_read_like_the_rest():
    assert moods(*[review("I love this mug, it is great")] * 5, review("Great mug")) == (6, 0, 0, 0)
    german = [review("Die Tasse ist schön und das Material auch")] * 5
    assert moods(*german, review("Super Service")) == (0, 0, 0, 6)


def test_words_are_compared_with_ratings():
    rows = [
        review("I love it, this is great", 5),
        review("This is terrible, I hate it", 5),  # the words say unhappy
        review("It is a mug", 5),  # no opinion in the words
        review("I love it, this is great"),
    ]
    found = summarise(rows)
    assert (found["rated"], found["estimated"], found["compared"], found["agreed"]) == (3, 1, 2, 1)


def test_the_mood_of_every_review_is_kept_in_their_order():
    """A capital says that the rating decided, a small letter that the words did."""
    rows = [
        review("I love it, this is great", 5),
        review("This is terrible, I hate it"),
        review("It is a mug", 3),
        review("It is a mug"),
    ]
    found = summarise(rows)
    assert found["moods"] == "Hum-".replace("m", "M")
    assert found["scales"] == {"1": 5}


def test_moods_are_counted_by_month():
    rows = [
        review("Mug", 5, day=date(2026, 1, 3)),
        review("Mug", 1, day=date(2026, 1, 30)),
        review("Mug", 3, day=date(2026, 3, 1)),
        review("It is a mug", day=date(2026, 3, 2)),
        review("Mug", 5),
    ]
    # February had no review, and that is a month too.
    assert summarise(rows)["months"] == [
        {"month": "2026-01-01", "happy": 1, "mixed": 0, "unhappy": 1, "not_judged": 0},
        {"month": "2026-02-01", "happy": 0, "mixed": 0, "unhappy": 0, "not_judged": 0},
        {"month": "2026-03-01", "happy": 0, "mixed": 1, "unhappy": 0, "not_judged": 1},
    ]


def test_themes_are_what_sets_unhappy_reviews_apart():
    rows = [review("The handle broke after a week", 1)] * 6
    rows += [review("The colour faded", 2)] * 3
    rows += [review("The colour is lovely", 5)] * 20
    found = summarise(rows)
    themes = {theme["term"]: theme for theme in found["unhappy_themes"]}
    assert themes["handle broke"]["reviews"] == 6
    assert themes["handle broke"]["share"] == "0.666667"
    # In 3 of 9 unhappy reviews, but in every happy one.
    assert "colour" not in themes
    assert [quote["text"] for quote in themes["handle broke"]["quotes"]] == [
        "The handle broke after a week"
    ]


def test_words_in_indian_scripts_stay_whole():
    assert terms("बहुत अच्छा कप") == {"अच्छा", "कप", "अच्छा कप"}
    assert "బాగుంది" in terms("చాలా బాగుంది")


def test_small_words_of_other_languages_are_no_theme():
    assert terms("Die Tasse ist leider nicht dicht") >= {"tasse", "dicht"}
    assert not terms("Die Tasse ist leider nicht dicht") & {"die", "ist", "nicht"}
    # In English, "die" and "hat" are ordinary words.
    assert "hat" in terms("This is a warm hat and I like it")
