"""The forecast on made-up weeks whose pattern is known."""

import math
from datetime import date, timedelta
from decimal import Decimal

import numpy as np
import pytest

from app.analytics import forecast
from app.metrics.sales import Bucket

MONDAY = date(2023, 1, 2)
YEAR = 365.25 / 7


def weeks(revenues, orders=None, first_partial=False, last_partial=False):
    """Weeks in a row. A week with no revenue has no orders, unless given."""
    last = len(revenues) - 1
    return [
        Bucket(
            start=MONDAY + timedelta(weeks=n),
            end=MONDAY + timedelta(weeks=n, days=6),
            revenue=Decimal(str(round(float(revenue), 2))),
            orders=orders[n] if orders else int(revenue != 0),
            partial=(n == 0 and first_partial) or (n == last and last_partial),
        )
        for n, revenue in enumerate(revenues)
    ]


def noise(count, size, seed=1):
    return np.random.default_rng(seed).normal(0, size, count)


def errors(found):
    return {item["key"]: Decimal(item["error"]) for item in found["test"]["methods"]}


# --- How much data -----------------------------------------------------------------


def test_25_weeks_are_refused_and_26_are_not():
    short = forecast.predict(weeks(1000 + noise(25, 50)))
    assert short["reason"] == "A forecast needs 26 full weeks of sales in a row. Yours have 25."
    assert (short["weeks"], short["test"]) == ([], None)
    enough = forecast.predict(weeks(1000 + noise(26, 50)))
    assert enough["reason"] is None
    # A sixth of 26 weeks.
    assert len(enough["weeks"]) == 4


def test_weeks_that_are_only_partly_covered_do_not_count():
    found = forecast.predict(weeks(1000 + noise(27, 50), first_partial=True, last_partial=True))
    assert found["reason"].endswith("Yours have 25.")
    found = forecast.predict(weeks([90, *(1000 + noise(30, 50)), 5], None, True, True))
    assert (len(found["history"]), found["partial_weeks"]) == (30, 2)
    # It starts right after the last full week, in the week that has begun.
    assert found["weeks"][0]["start"] == (MONDAY + timedelta(weeks=31)).isoformat()


def test_only_the_weeks_since_a_long_gap_are_used():
    """Two years with 13 weeks missing: not a shop that sold nothing."""
    before, after = 1000 + noise(50, 50), 1000 + noise(41, 50, seed=2)
    found = forecast.predict(weeks([*before, *[0] * 13, *after]))
    assert len(found["history"]) == 41
    assert found["gap"] == {
        "start": (MONDAY + timedelta(weeks=50)).isoformat(),
        "end": (MONDAY + timedelta(weeks=63) - timedelta(days=1)).isoformat(),
        "weeks_before": 50,
    }
    few = forecast.predict(weeks([*before, *[0] * 13, *after[:10]]))
    assert few["reason"].startswith(
        "A forecast needs 26 full weeks of sales in a row. Yours have 10, counted from "
    )


def test_a_closed_shop_is_three_weeks_of_zero():
    values = [*(1000 + noise(20, 50)), 0, 0, 0, *(1000 + noise(20, 50))]
    found = forecast.predict(weeks(values))
    assert (len(found["history"]), found["gap"]) == (43, None)


# --- Which method ------------------------------------------------------------------


def test_a_trend_is_found():
    steps = np.arange(60)
    found = forecast.predict(weeks(1000 + 15 * steps + noise(60, 40)))
    assert found["better"]
    assert found["method"] in ("smoothing", "arima")
    # The last week was near 1885 and it grows by 15 a week.
    assert float(found["weeks"][-1]["expected"]) == pytest.approx(1000 + 15 * 69, rel=0.05)


def test_a_yearly_season_is_found_with_two_years():
    steps = np.arange(130)
    season = 300 * np.sin(2 * np.pi * steps / YEAR)
    found = forecast.predict(weeks(1000 + season + noise(130, 40)))
    assert found["better"]
    assert found["method"] in ("smoothing_season", "arima_season")
    expected = [float(week["expected"]) for week in found["weeks"]]
    truth = [1000 + 300 * math.sin(2 * math.pi * step / YEAR) for step in range(130, 143)]
    assert np.abs(np.array(expected) - truth).mean() < 60


@pytest.mark.parametrize(("count", "yearly"), [(103, False), (104, True)])
def test_a_yearly_season_needs_104_weeks(count, yearly):
    found = errors(forecast.predict(weeks(1000 + noise(count, 40))))
    assert ("last_year" in found, "arima_season" in found) == (yearly, yearly)
    assert ("last_week" in found) != yearly


def test_last_year_with_the_growth_since():
    """The last 8 weeks sold 10% more than the same weeks a year before."""
    rule = forecast.METHODS["last_year_grown"]
    past = np.array([100.0] * 8 + [200, 300] + [100] * 42 + [110] * 8)
    assert rule(past, 2) == pytest.approx([220, 330])
    with pytest.raises(ValueError):
        rule(np.array([0.0] * 8 + [100] * 52), 2)


def test_a_growing_company_is_not_told_last_years_amounts():
    """Repeating last year is too low in every test. With the growth it is not."""
    steps = np.arange(110)
    season = 1 + 0.25 * np.sin(2 * np.pi * steps / YEAR)
    found = forecast.predict(weeks((1000 + 6 * steps) * season + noise(110, 80)))
    off = errors(found)
    assert off["last_year_grown"] < off["last_year"] / 2
    assert found["test"]["simple"] == "last_year_grown"
    assert 0 < found["test"]["too_low"] < 10


def test_a_rule_that_fails_at_the_end_is_replaced(monkeypatch):
    """It could be tested on earlier weeks, and cannot be used on the latest."""

    def fails_at_the_end(past, ahead):
        if len(past) == 40:
            raise ValueError("no growth from nothing")
        return np.repeat(1000.0, ahead)

    monkeypatch.setattr(forecast, "METHODS", {**forecast.METHODS, "last_week": fails_at_the_end})
    found = forecast.predict(weeks(1000 + noise(40, 50)))
    assert found["test"]["simple"] == "last_week"
    assert (found["method"], len(found["weeks"])) == ("average", 6)
    expects = {item["key"]: item["expects"] for item in found["test"]["methods"]}
    assert expects["last_week"] is None
    assert expects["average"] == found["total"]["expected"]
    assert found["test"]["error"] == next(
        item["error"] for item in found["test"]["methods"] if item["key"] == "average"
    )


def test_noise_stays_with_a_simple_rule():
    """12 companies whose sales have no pattern. Luck may fool the tests once."""
    claims = [forecast.predict(weeks(1000 + noise(40, 100, seed)))["better"] for seed in range(12)]
    assert sum(claims) <= 1


def test_a_method_must_be_closer_in_9_of_10_rounds():
    def closer_in(rounds, near=1.0, far=11.0):
        return np.where(np.arange(10)[:, None] < rounds, near, far) * np.ones((10, 4))

    simple = np.full((10, 4), 10.0)
    assert forecast.choose({"average": simple, "arima": closer_in(8)}) == ("average", "average")
    assert forecast.choose({"average": simple, "arima": closer_in(9)}) == ("arima", "average")
    # Closer in most rounds, but very wrong in the last.
    wild = closer_in(9, near=9.0, far=99.0)
    assert forecast.choose({"average": simple, "arima": wild}) == ("average", "average")


def test_a_method_must_save_a_tenth_of_the_error():
    """On weeks without a pattern a method is often closer by next to nothing."""
    simple = np.full((10, 4), 10.0)
    assert forecast.choose({"average": simple, "arima": simple * 0.91})[0] == "average"
    assert forecast.choose({"average": simple, "arima": simple * 0.89})[0] == "arima"


def test_a_method_that_cannot_be_fitted_is_left_out(monkeypatch):
    def broken(past, ahead):
        raise np.linalg.LinAlgError("singular matrix")

    methods = {**forecast.METHODS, "arima": broken, "smoothing": lambda past, n: np.full(n, np.nan)}
    monkeypatch.setattr(forecast, "METHODS", methods)
    found = forecast.predict(weeks(1000 + noise(40, 50)))
    assert found["reason"] is None
    assert set(errors(found)) == {"last_week", "average"}


# --- The tests on the past -----------------------------------------------------------


def test_errors_worked_out_by_hand():
    """26 weeks, 4 ahead, tested from week 13 to week 22. Revenue is 100 every
    week, and 200 in the last. "The last week again" and "the average" both say
    100 in every round, and only the last round contains the 200: 100 off."""
    found = forecast.predict(weeks([100] * 25 + [200]))
    test = found["test"]
    assert len(test["rounds"]) == 10
    actual = 9 * 400 + 500
    assert errors(found)["last_week"] == errors(found)["average"] == Decimal("0.02439")
    assert round(100 / actual, 6) == 0.02439
    first, last = test["rounds"][0], test["rounds"][-1]
    assert first == {
        "start": (MONDAY + timedelta(weeks=13)).isoformat(),
        "end": (MONDAY + timedelta(weeks=17) - timedelta(days=1)).isoformat(),
        "expected": "400.00",
        "actual": "400.00",
        "difference": "0",
    }
    assert (last["expected"], last["actual"]) == ("400.00", "500.00")
    assert last["difference"] == "-0.2"
    assert (test["too_low"], test["too_high"]) == (1, 0)


def test_no_share_of_nothing_sold():
    """In the last round, sales and returns cancel out."""
    found = forecast.predict(weeks([*(1000 + noise(34, 50)), *[100, -100] * 3]))
    last = found["test"]["rounds"][-1]
    assert (last["actual"], last["difference"]) == ("0.00", None)


def test_a_round_never_sees_later_weeks(monkeypatch):
    values = np.round(1000 + noise(60, 100), 2)
    seen = []

    def watched(past, ahead):
        seen.append(past.copy())
        return np.repeat(past[-1], ahead)

    monkeypatch.setattr(forecast, "METHODS", {**forecast.METHODS, "arima": watched})
    rounds = forecast.predict(weeks(values))["test"]["rounds"]
    starts = [(date.fromisoformat(item["start"]) - MONDAY).days // 7 for item in rounds]
    assert [len(past) for past in seen[:10]] == starts
    assert starts == sorted(set(starts))
    assert starts[-1] == 50  # the last round ends with the last week that is known
    assert all(np.array_equal(past, values[: len(past)]) for past in seen)


def test_the_range_holds_8_in_10_errors():
    # 0.8 x 11 = 8.8, so the 9th of 10.
    assert forecast.wide_enough(np.array([5, 1, 2, 3, 4, 6, 7, 8, 9, 10])) == 9
    # With 3 values nothing narrower than the largest is certain.
    assert forecast.wide_enough(np.array([5, 1, 2])) == 5


def test_the_range_grows_and_covers_what_happens():
    """Weeks that wander off. Checked on weeks that the forecast never saw."""
    inside = total = 0
    for seed in range(8):
        values = 5000 + noise(100, 100, seed).cumsum()
        found = forecast.predict(weeks(values[:87]))
        sizes = [float(week["high"]) - float(week["low"]) for week in found["weeks"]]
        assert sizes == sorted(sizes)
        for week, actual in zip(found["weeks"], values[87:], strict=True):
            inside += float(week["low"]) <= actual <= float(week["high"])
            total += 1
    assert 0.65 < inside / total <= 1


def test_the_total_has_a_narrower_range_than_its_weeks_added_up():
    found = forecast.predict(weeks(1000 + noise(80, 100)))
    ahead, total = found["weeks"], found["total"]
    assert Decimal(total["expected"]) == sum(Decimal(week["expected"]) for week in ahead)
    added = sum(Decimal(week["high"]) - Decimal(week["low"]) for week in ahead)
    assert Decimal(total["high"]) - Decimal(total["low"]) < added


# --- Unusual weeks -------------------------------------------------------------------


def test_the_same_revenue_every_week():
    found = forecast.predict(weeks([500] * 40))
    assert not found["better"]
    assert {week["expected"] for week in found["weeks"]} == {"500.00"}
    assert found["weeks"][0]["low"] == found["weeks"][0]["high"] == "500.00"
    assert found["test"]["error"] == "0"


def test_revenue_below_zero():
    """Returns can outweigh sales. A company that never fell below zero is not
    told that it might."""
    values = 200 + noise(60, 200)
    assert min(values) < 0
    assert forecast.predict(weeks(values))["reason"] is None
    positive = np.abs(values)
    assert all(float(w["low"]) >= 0 for w in forecast.predict(weeks(positive))["weeks"])


def test_the_tests_judge_what_would_have_been_said():
    """After a steep fall a trend points below zero. Nobody would have been told
    that, so it must not count as an error either."""
    values = np.maximum(1000 - 32 * np.arange(36), 5)
    found = forecast.predict(weeks(values))
    assert min(float(item["expected"]) for item in found["test"]["rounds"]) >= 0
    revenue = np.array(values, dtype=float)
    said = forecast._tested(revenue, forecast._starts(36, 6, False), 6)
    assert min(rounds.min() for rounds in said.values()) >= 0


def test_few_sales():
    """One order every third week."""
    values = [900 if n % 3 == 0 else 0 for n in range(48)]
    found = forecast.predict(weeks(values))
    assert found["reason"] is None
    assert not found["better"]


def test_what_every_method_expects():
    """So that a reader sees when they disagree. After a fall, the last week and
    the average say something else."""
    found = forecast.predict(weeks([1000] * 39 + [200]))
    expects = {item["key"]: item["expects"] for item in found["test"]["methods"]}
    assert expects["last_week"] == "1200.00"  # 6 weeks of 200
    assert expects["average"] == "5400.00"  # 6 weeks of (7 x 1000 + 200) / 8
    assert expects[found["method"]] == found["total"]["expected"]


def test_only_returns():
    found = forecast.predict(weeks([-10] * 40))
    assert found["reason"] == (
        "Returns outweigh sales in the weeks a forecast would be tested on, so its accuracy "
        "cannot be shown."
    )
