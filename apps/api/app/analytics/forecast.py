"""Revenue in the coming weeks, by the method that was closest in tests on the past.

Each test round stands at an earlier week, forecasts from the weeks before it,
and is compared with what happened. A method only replaces a simple rule when
these rounds show that it is better, and the range comes from the errors made.
"""

import math
import warnings
from collections.abc import Callable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
from sqlalchemy.orm import Session

from app.analytics.minimums import MINIMUMS
from app.core.models import Organisation
from app.core.numbers import ratio
from app.metrics.sales import Bucket, by_week, data_range

ROUNDS = 10
# A method replaces a simple rule when it is closer in 9 of 10 rounds and saves a
# tenth of the error. With less, weeks without any pattern often seem to have one.
CLOSER = 0.9
SAVES = 0.1
HELD = 0.8  # of the errors, that a range is wide enough for
LONGEST = 13  # weeks ahead
LATELY = 8  # weeks that say how much is sold now
GAP = 4  # weeks without an order, after which a file is probably missing
YEAR = 365.25 / 7

Method = Callable[[np.ndarray, int], np.ndarray]


# --- The methods ---------------------------------------------------------------------


def _last_year(past: np.ndarray, ahead: int) -> np.ndarray:
    return past[len(past) - 52 : len(past) - 52 + ahead]


def _last_year_grown(past: np.ndarray, ahead: int) -> np.ndarray:
    before = past[-52 - LATELY : -52].sum()
    if len(past) < 52 + LATELY or before <= 0:
        raise ValueError("There is nothing to measure growth from.")
    return _last_year(past, ahead) * (past[-LATELY:].sum() / before)


def _last_week(past: np.ndarray, ahead: int) -> np.ndarray:
    return np.repeat(past[-1], ahead)


def _average(past: np.ndarray, ahead: int) -> np.ndarray:
    return np.repeat(past[-LATELY:].mean(), ahead)


def _fitted(fit: Method) -> Method:
    """Around 1, because the fitting is unreliable for amounts in millions."""

    def run(past: np.ndarray, ahead: int) -> np.ndarray:
        if np.ptp(past) == 0:
            return np.repeat(past[-1], ahead)
        scale = np.abs(past).mean()
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return fit(past / scale, ahead) * scale

    return run


@_fitted
def _smoothing(past: np.ndarray, ahead: int) -> np.ndarray:
    # Imported here, because it takes seconds and short histories never need it.
    from statsmodels.tsa.holtwinters import ExponentialSmoothing

    fits = [
        ExponentialSmoothing(
            past, trend=trend, damped_trend=trend is not None, initialization_method="estimated"
        ).fit()
        for trend in (None, "add")
    ]
    return min(fits, key=lambda fit: fit.aicc).forecast(ahead)


@_fitted
def _arima(past: np.ndarray, ahead: int) -> np.ndarray:
    from statsmodels.tsa.arima.model import ARIMA

    kinds = (((1, 0, 0), "c"), ((0, 1, 1), "n"), ((1, 1, 1), "n"), ((0, 1, 1), "t"))
    # Without the standard errors, which nothing here uses.
    fits = [ARIMA(past, order=order, trend=trend).fit(cov_type="none") for order, trend in kinds]
    return min(fits, key=lambda fit: fit.aicc).forecast(ahead)


def _waves(steps: np.ndarray) -> np.ndarray:
    return np.column_stack(
        [wave(2 * np.pi * times * steps / YEAR) for times in (1, 2) for wave in (np.sin, np.cos)]
    )


def _with_season(method: Method) -> Method:
    """Takes the yearly season out, forecasts the rest, and puts it back."""

    def run(past: np.ndarray, ahead: int) -> np.ndarray:
        steps = np.arange(len(past))
        facts = np.column_stack([np.ones(len(past)), steps, _waves(steps)])
        season = np.linalg.lstsq(facts, past, rcond=None)[0][2:]
        rest = method(past - _waves(steps) @ season, ahead)
        return rest + _waves(np.arange(len(past), len(past) + ahead)) @ season

    return run


METHODS: dict[str, Method] = {
    "last_year": _last_year,
    "last_year_grown": _last_year_grown,
    "last_week": _last_week,
    "average": _average,
    "smoothing": _smoothing,
    "arima": _arima,
    "smoothing_season": _with_season(_smoothing),
    "arima_season": _with_season(_arima),
}
SIMPLE = ("last_year", "last_year_grown", "last_week", "average")
YEARLY = ("last_year", "last_year_grown", "smoothing_season", "arima_season")

ABOUT = {
    "last_year": ("Same week last year", "Repeats the revenue of the same week a year before."),
    "last_year_grown": (
        "Same week last year, with the growth since",
        "Changes last year's weeks by as much as the last 8 weeks differ from the same 8 weeks "
        "a year before.",
    ),
    "last_week": ("The last week again", "Repeats the revenue of the last full week."),
    "average": ("Average of the last 8 weeks", "The same amount for every week."),
    "smoothing": (
        "Exponential smoothing",
        "Follows the level and the trend, and gives recent weeks more weight.",
    ),
    "arima": ("ARIMA", "Learns how each week depends on the weeks before it."),
    "smoothing_season": (
        "Exponential smoothing with a yearly season",
        "Takes out what repeats every year, follows the level and the trend of the rest, and "
        "puts it back.",
    ),
    "arima_season": (
        "ARIMA with a yearly season",
        "Takes out what repeats every year, learns how each week depends on the weeks before it, "
        "and puts it back.",
    ),
}


# --- Tests on the past ---------------------------------------------------------------


def _horizon(count: int) -> int:
    return min(LONGEST, count // 6)


def _starts(count: int, ahead: int, yearly: bool) -> list[int]:
    """The first forecast week of each round. At least half of the history comes
    before it, and the last round ends with the last week that is known."""
    first = max(52 + LATELY if yearly else 0, count // 2)
    return sorted({round(step) for step in np.linspace(first, count - ahead, ROUNDS)})


def _says(key: str, past: np.ndarray, ahead: int) -> np.ndarray | None:
    """What a method expects after these weeks. None when it cannot be used on them."""
    try:
        expected = METHODS[key](past, ahead)
    except (ValueError, np.linalg.LinAlgError):
        return None
    if not np.isfinite(expected).all():
        return None
    # A company that never fell below zero is not told that it might.
    return np.maximum(expected, 0) if past.min() >= 0 else expected


def _tested(revenue: np.ndarray, starts: list[int], ahead: int) -> dict[str, np.ndarray]:
    """What each method would have said, by round and week. A method that cannot
    be fitted to one of the rounds is left out."""
    yearly = len(revenue) >= MINIMUMS.forecast_yearly_season_weeks
    said = {}
    for key in METHODS:
        if (key in YEARLY and not yearly) or (key == "last_week" and yearly):
            continue
        rounds = [_says(key, revenue[:start], ahead) for start in starts]
        if all(expected is not None for expected in rounds):
            said[key] = np.array(rounds)
    return said


def choose(errors: dict[str, np.ndarray]) -> tuple[str, str]:
    """The method to use, and the best simple rule. `errors` has the absolute
    error by round and week."""
    by_total = sorted(errors, key=lambda key: errors[key].sum())
    simple = next(key for key in by_total if key in SIMPLE)
    for key in by_total:
        if key == simple:
            break
        closer = (errors[key].sum(axis=1) < errors[simple].sum(axis=1)).sum()
        saves = errors[key].sum() <= (1 - SAVES) * errors[simple].sum()
        if saves and closer >= math.ceil(CLOSER * len(errors[key])):
            return key, simple
    return simple, simple


def wide_enough(errors: np.ndarray) -> float:
    """The error that a new one stays within 8 times in 10, if it is like these."""
    ordered = np.sort(np.abs(errors), axis=None)
    return float(ordered[min(len(ordered), math.ceil(HELD * (len(ordered) + 1))) - 1])


def _ranges(errors: np.ndarray) -> np.ndarray:
    """For each week ahead, from the errors made at that distance and one week
    around it. Looking further ahead is never called more certain."""
    ahead = errors.shape[1]
    near = [wide_enough(errors[:, max(0, step - 1) : step + 2]) for step in range(ahead)]
    return np.maximum.accumulate(near)


def _inside(errors: np.ndarray) -> int:
    """Weeks that fell inside a range made from the other rounds."""
    return sum(
        int((errors[number] <= _ranges(np.delete(errors, number, axis=0))).sum())
        for number in range(len(errors))
    )


# --- The forecast --------------------------------------------------------------------


def _money(value: float) -> Decimal:
    return Decimal(repr(round(float(value), 2))).quantize(Decimal("0.01")) + 0


def _around(expected: Decimal, half: float, floor: bool) -> dict[str, str]:
    low, high = expected - _money(half), expected + _money(half)
    return {
        "expected": str(expected),
        "low": str(max(low, Decimal("0.00")) if floor else low),
        "high": str(high),
    }


def _since_gap(weeks: list[Bucket]) -> tuple[list[Bucket], dict[str, Any] | None]:
    """The weeks since orders were last missing for long, and that gap."""
    empty = 0
    for number in range(len(weeks) - 1, -1, -1):
        empty = 0 if weeks[number].orders else empty + 1
        if empty < GAP:
            continue
        first, end = number, number + GAP
        while first and not weeks[first - 1].orders:
            first -= 1
        gap = {
            "start": weeks[first].start.isoformat(),
            "end": weeks[end - 1].end.isoformat(),
            "weeks_before": first,
        }
        return weeks[end:], gap
    return weeks, None


def _plain(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _round(weeks: list[Bucket], guess: np.ndarray) -> dict[str, str | None]:
    """One test: what was expected of all its weeks together, and what they sold."""
    expected, actual = _money(guess.sum()), sum((week.revenue for week in weeks), Decimal("0.00"))
    return {
        "start": weeks[0].start.isoformat(),
        "end": weeks[-1].end.isoformat(),
        "expected": str(expected),
        "actual": str(actual),
        "difference": _plain(ratio(expected - actual, actual)) if actual > 0 else None,
    }


def _day(day: date) -> str:
    return f"{day.day} {day:%b %Y}"


def predict(weeks: list[Bucket]) -> dict[str, Any]:
    full = [week for week in weeks if not week.partial]
    used, gap = _since_gap(full)
    found: dict[str, Any] = {
        "reason": None,
        "partial_weeks": len(weeks) - len(full),
        "gap": gap,
        "history": [
            {
                "start": week.start.isoformat(),
                "end": week.end.isoformat(),
                "revenue": str(week.revenue),
            }
            for week in used
        ],
        "weeks": [],
        "total": None,
        "method": None,
        "better": False,
        "test": None,
    }
    if len(used) < MINIMUMS.forecast_weeks:
        since = (
            f", counted from {_day(used[0].start)}, after weeks without any order"
            if gap and used
            else ""
        )
        found["reason"] = (
            f"A forecast needs {MINIMUMS.forecast_weeks} full weeks of sales in a row. "
            f"Yours have {len(used)}{since}."
        )
        return found

    revenue = np.array([float(week.revenue) for week in used])
    ahead = _horizon(len(used))
    yearly = len(used) >= MINIMUMS.forecast_yearly_season_weeks
    starts = _starts(len(used), ahead, yearly)
    actual = np.array([revenue[start : start + ahead] for start in starts])
    sold = sum(
        (week.revenue for start in starts for week in used[start : start + ahead]), Decimal(0)
    )
    if sold <= 0:
        found["reason"] = (
            "Returns outweigh sales in the weeks a forecast would be tested on, so its accuracy "
            "cannot be shown."
        )
        return found

    said = _tested(revenue, starts, ahead)
    errors = {key: np.abs(rounds - actual) for key, rounds in said.items()}
    best, simple = choose(errors)
    # One that did well in the tests can still fail on the latest weeks.
    from_now = {key: _says(key, revenue, ahead) for key in said}
    says = {
        key: [_money(value) for value in expected]
        for key, expected in from_now.items()
        if expected is not None
    }
    method = next(key for key in (best, simple, "average") if key in says)

    floor = bool(revenue.min() >= 0)
    amounts = says[method]
    totals = said[method].sum(axis=1) - actual.sum(axis=1)
    next_week = used[-1].start + timedelta(weeks=1)
    found["method"], found["better"] = method, method not in SIMPLE
    found["weeks"] = [
        {
            "start": (next_week + timedelta(weeks=step)).isoformat(),
            "end": (next_week + timedelta(weeks=step, days=6)).isoformat(),
            **_around(amount, half, floor),
        }
        for step, (amount, half) in enumerate(zip(amounts, _ranges(errors[method]), strict=True))
    ]
    found["total"] = _around(sum(amounts, Decimal("0.00")), wide_enough(totals), floor)

    def share(key: str) -> str:
        return _plain(ratio(_money(errors[key].sum()), sold))

    found["test"] = {
        "error": share(method),
        "simple": simple,
        "simple_error": share(simple),
        "too_low": int((totals < 0).sum()),
        "too_high": int((totals > 0).sum()),
        "inside": _inside(errors[method]),
        "weeks": errors[method].size,
        "rounds": [
            _round(used[start : start + ahead], guess)
            for start, guess in zip(starts, said[method], strict=True)
        ],
        "methods": [
            {
                "key": key,
                "name": ABOUT[key][0],
                "how": ABOUT[key][1],
                "simple": key in SIMPLE,
                "expects": str(sum(says[key], Decimal("0.00"))) if key in says else None,
                "error": share(key),
                "closer": int((errors[key].sum(axis=1) < errors[simple].sum(axis=1)).sum()),
            }
            for key in sorted(errors, key=lambda key: errors[key].sum())
        ],
    }
    return found


def analyse(session: Session, organisation: Organisation) -> dict[str, Any]:
    data = data_range(session, organisation)
    return predict(by_week(session, organisation, data) if data else [])
