"""Which subscribers are likely to cancel in the next 90 days.

The question is always the same: on some day, who has a subscription, and who
has none 90 days later? Older days, whose answers are known, train the model.
The latest day with a known answer tests it. Every answer used for training was
known before the test day, so the test is about the future.

Only what was known on the day itself goes in. A later cancellation, a planned
end date, and the customer's segment today would all give the answer away.
"""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

import numpy as np
from scipy.stats import hypergeom
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.analytics.levels import LEVELS, level_of
from app.analytics.minimums import MINIMUMS
from app.core.models import Organisation, Subscription
from app.core.numbers import plain
from app.metrics.customers import _orders
from app.metrics.period import Period
from app.metrics.sales import data_range
from app.metrics.subscriptions import known_range

HORIZON = 90
STEP = 30  # days between two training days
MAX_TRAINING_DAYS = 12
MAX_LISTED = 500
# How often picking at random may do as well, for the ranking to count as real.
LUCK = 0.05
LONGEST = 365  # the longest wait since a purchase that counts, also for "never"
# Sales may end this many days before the subscriptions. If they end earlier,
# everybody would seem to have stopped buying.
SALES_LAG = 7
MIN_PLAN_SHARE = 0.05

BARS = 10  # of the chart that shows how the chances are spread


@dataclass(frozen=True)
class History:
    """Subscriptions sorted by customer and start, and purchases. Days are
    ordinals. `end` is far in the future while a subscription runs. `since` is
    when the customer last became a subscriber, so a new plan that follows the
    old one goes on, and coming back later starts again."""

    names: list[str]
    customer: np.ndarray
    start: np.ndarray
    end: np.ndarray
    since: np.ndarray
    price: np.ndarray
    plan: np.ndarray
    bought_by: np.ndarray
    bought_on: np.ndarray
    sales: Period | None


RUNNING = date.max.toordinal()


def _since(customer: np.ndarray, start: np.ndarray, end: np.ndarray) -> np.ndarray:
    since = start.copy()
    until = end.copy()  # the last day of the unbroken stretch so far
    for at in range(1, len(start)):
        if customer[at] == customer[at - 1] and start[at] <= until[at - 1] + 1:
            since[at] = since[at - 1]
            until[at] = max(until[at], until[at - 1])
    return since


def build(
    subscriptions: Sequence[tuple[str, date, date | None, Decimal | None, str | None]],
    purchases: Iterable[tuple[str, date]],
    sales: Period | None,
) -> History:
    """From customer, start, end, price and plan, in order of customer and start.
    `sales` is what the sales data covers, whoever bought."""
    names = list(dict.fromkeys(row[0] for row in subscriptions))
    index = {name: number for number, name in enumerate(names)}
    bought = np.array(
        [(index[who], day.toordinal()) for who, day in purchases if who in index], dtype=int
    ).reshape(-1, 2)
    customer = np.array([index[row[0]] for row in subscriptions], dtype=int)
    start = np.array([row[1].toordinal() for row in subscriptions], dtype=int)
    end = np.array([row[2].toordinal() if row[2] else RUNNING for row in subscriptions], dtype=int)
    return History(
        names=names,
        customer=customer,
        start=start,
        end=end,
        since=_since(customer, start, end),
        price=np.array([np.nan if row[3] is None else float(row[3]) for row in subscriptions]),
        plan=np.array([row[4] or "" for row in subscriptions], dtype=object),
        bought_by=bought[:, 0],
        bought_on=bought[:, 1],
        sales=sales,
    )


def load(session: Session, organisation: Organisation, known: Period) -> History:
    ours = Subscription.currency == organisation.currency
    rows = session.execute(
        select(
            Subscription.customer_ref,
            Subscription.start_date,
            Subscription.end_date,
            case((ours, Subscription.price)),
            Subscription.plan,
        )
        .where(
            Subscription.organisation_id == organisation.id,
            Subscription.is_current,
            Subscription.start_date <= known.end,
        )
        .order_by(Subscription.customer_ref, Subscription.start_date, Subscription.id)
    ).all()
    orders = _orders(organisation, Period(date(1900, 1, 1), known.end))
    purchases = session.execute(
        select(orders.c.customer, orders.c.day).where(
            orders.c.customer.is_not(None), orders.c.amount > 0
        )
    )
    return build(
        [tuple(row) for row in rows],
        (tuple(row) for row in purchases),
        data_range(session, organisation),
    )


def subscribed(history: History, day: int) -> np.ndarray:
    """For every customer, whether they have a subscription on that day."""
    running = (history.start <= day) & (history.end >= day)
    found = np.zeros(len(history.names), dtype=bool)
    found[history.customer[running]] = True
    return found


@dataclass(frozen=True)
class Snapshot:
    """What was known about each subscriber on one day."""

    customer: np.ndarray
    tenure: np.ndarray
    price: np.ndarray
    plan: np.ndarray
    quiet: np.ndarray
    recent: np.ndarray


def reach_of_sales(history: History, first_day: int, today: int) -> int:
    """For how many days back the purchases before every one of these days are
    known. 0 when the sales data does not cover them, so that a gap in the data
    is never taken for a customer who stopped buying."""
    if history.sales is None or history.sales.end.toordinal() < today - SALES_LAG:
        return 0
    known = first_day - history.sales.start.toordinal() + 1
    return min(known, LONGEST) if known >= HORIZON else 0


def snapshot(history: History, day: int, reach: int = LONGEST) -> Snapshot:
    size = len(history.names)
    # Rows are in order of start, so the last write is the newest subscription.
    running = np.flatnonzero((history.start <= day) & (history.end >= day))
    row = np.full(size, -1)
    row[history.customer[running]] = running
    who = np.flatnonzero(row >= 0)
    # A few days without sales data at the end must not count as quiet days.
    latest = min(day, history.sales.end.toordinal()) if history.sales else day
    before = history.bought_on <= latest
    last = np.full(size, 0)
    np.maximum.at(last, history.bought_by[before], history.bought_on[before])
    recent = np.bincount(
        history.bought_by[before & (history.bought_on > latest - HORIZON)], minlength=size
    )
    return Snapshot(
        customer=who,
        tenure=day - history.since[row[who]],
        price=history.price[row[who]],
        plan=history.plan[row[who]],
        quiet=np.minimum(np.where(last[who] > 0, latest - last[who], reach), reach),
        recent=recent[who],
    )


@dataclass(frozen=True)
class Columns:
    """Which facts the model gets, decided on the training days only."""

    plans: tuple[str, ...]
    usual_price: float | None
    purchases: bool


def choose_columns(days: list[Snapshot], reach: int) -> Columns:
    price = np.concatenate([item.price for item in days])
    plans = Counter(plan for item in days for plan in item.plan)
    recent = np.concatenate([item.recent for item in days])
    known = price[~np.isnan(price)]
    common = [
        name
        for name, count in sorted(plans.items())
        if name and count >= MIN_PLAN_SHARE * plans.total()
    ]
    return Columns(
        plans=tuple(common) if len(plans) > 1 else (),
        usual_price=float(np.median(known)) if len(known) and known.min() < known.max() else None,
        purchases=bool(reach and recent.any()),
    )


def matrix(item: Snapshot, columns: Columns) -> np.ndarray:
    parts = [np.log1p(item.tenure)]
    if columns.usual_price is not None:
        parts.append(np.where(np.isnan(item.price), columns.usual_price, item.price))
    if columns.purchases:
        parts += [np.log1p(item.quiet), np.log1p(item.recent)]
    parts += [(item.plan == plan).astype(float) for plan in columns.plans]
    return np.column_stack(parts).astype(float)


def names_of(columns: Columns) -> list[str]:
    return [
        "tenure",
        *(["price"] if columns.usual_price is not None else []),
        *(["quiet", "recent"] if columns.purchases else []),
        *(f"plan:{plan}" for plan in columns.plans),
    ]


def _fit(days: list[Snapshot], answers: list[np.ndarray], columns: Columns) -> Any:
    # One table, filled day by day and scaled in place. Copies of it are most of
    # the memory that this analysis needs.
    table = np.empty((sum(len(item.customer) for item in days), len(names_of(columns))))
    at = 0
    for item in days:
        table[at : at + len(item.customer)] = matrix(item, columns)
        at += len(item.customer)
    model = make_pipeline(StandardScaler(copy=False), LogisticRegression(max_iter=1000))
    model.fit(table, np.concatenate(answers))
    model[0].copy = True  # what it is asked about later must stay as it is
    return model


def _days(number: int) -> str:
    return "1 day" if number == 1 else f"{number:,} days"


def _reason(name: str, item: Snapshot, at: int, reach: int) -> str:
    if name.startswith("plan:"):
        return f"On the {name.removeprefix('plan:')} plan."
    if name == "tenure":
        return f"Subscribed for {_days(int(item.tenure[at]))}, {{}} than most."
    if name == "price":
        return "Pays {} than most subscribers."
    quiet = int(item.quiet[at])
    if name == "quiet":
        if quiet >= reach:
            return f"No purchase in the last {_days(reach)} of your sales."
        return f"Last purchase {_days(quiet)} before your latest order, {{}} than most."
    number = int(item.recent[at])
    times = "1 purchase" if number == 1 else f"{number:,} purchases"
    return f"{times} in the last {HORIZON} days of your sales, {{}} than most."


_MORE_LESS = {
    "tenure": ("longer", "shorter"),
    "price": ("more", "less"),
    "quiet": ("longer", "shorter"),
    "recent": ("more", "fewer"),
}


def _reasons(
    model: Any, inputs: np.ndarray, names: list[str], item: Snapshot, at: int, reach: int
) -> list[str]:
    """The facts that raise this customer's risk the most. "Than most" is only
    said when it is true of more than half of the subscribers."""
    distance = model[0].transform(inputs[at : at + 1])[0]
    push = distance * model[-1].coef_[0]
    reasons = []
    for column in np.argsort(-push, kind="stable"):
        name = names[column]
        if push[column] < 0.1:
            break
        if name.startswith("plan:"):
            # "Not on the yearly plan" explains little, so only their own plan counts.
            if inputs[at, column]:
                reasons.append(_reason(name, item, at, reach))
            continue
        values = getattr(item, name)
        mine, everyone = values[at], len(values)
        above = distance[column] > 0
        # An unknown price is neither above nor below, and gives no reason.
        beyond = int(np.sum(values < mine) if above else np.sum(values > mine))
        if 2 * beyond > everyone:
            word = _MORE_LESS[name][0 if above else 1]
            reasons.append(_reason(name, item, at, reach).format(word))
    return reasons[:3]


def _not_enough(reason: str) -> dict[str, Any]:
    return {"reason": reason, "test": None, "customers": [], "others": []}


def _cancelled(history: History, item: Snapshot, day: int) -> np.ndarray:
    return ~subscribed(history, day + HORIZON)[item.customer]


def analyse(session: Session, organisation: Organisation) -> dict[str, Any]:
    known = known_range(session, organisation)
    if known is None:
        return _not_enough("There are no subscriptions that have started.")
    people, ended = session.execute(
        select(
            func.count(func.distinct(Subscription.customer_ref)),
            func.count().filter(Subscription.end_date <= known.end),
        ).where(Subscription.organisation_id == organisation.id, Subscription.is_current)
    ).one()
    wanted_people = MINIMUMS.churn_risk_subscribers
    wanted_ended = MINIMUMS.churn_risk_cancellations
    if people < wanted_people or ended < wanted_ended:
        return _not_enough(
            f"This needs {wanted_people:,} subscribers and {wanted_ended:,} ended subscriptions. "
            f"Your data has {people:,} and {ended:,}."
        )
    return predict(load(session, organisation, known), known)


def predict(history: History, known: Period) -> dict[str, Any]:
    today = known.end.toordinal()
    test_day = today - HORIZON
    training_days = [
        day
        for day in (test_day - HORIZON - STEP * number for number in range(MAX_TRAINING_DAYS))
        if day >= known.start.toordinal()
    ]
    reach = reach_of_sales(history, min(training_days, default=today), today)
    before = [snapshot(history, day, reach) for day in training_days]
    answers = [
        _cancelled(history, item, day) for item, day in zip(before, training_days, strict=True)
    ]
    test = snapshot(history, test_day, reach)
    outcome = _cancelled(history, test, test_day)
    least = MINIMUMS.churn_risk_test_cancellations
    learned = np.concatenate(answers) if answers else np.zeros(0, dtype=bool)
    left, left_before = int(outcome.sum()), int(learned.sum())
    stayed, stayed_before = len(outcome) - left, len(learned) - left_before
    if min(left, left_before, stayed, stayed_before) < least:
        return _not_enough(
            f"This needs at least {least} subscribers who cancelled and {least} who stayed, in "
            f"the last {HORIZON} days to test on and before that to learn from. In the last "
            f"{HORIZON} days {left:,} cancelled and {stayed:,} stayed. Before that it was "
            f"{left_before:,} and {stayed_before:,}."
        )

    columns = choose_columns(before, reach)
    model = _fit(before, answers, columns)
    odds = model.predict_proba(matrix(test, columns))[:, 1]
    everyone = len(outcome)
    average = float(learned.mean())
    picked = -(-everyone // 10)
    # Equal odds keep their order by customer, so a run can be repeated exactly.
    top = np.argsort(-odds, kind="stable")[:picked]
    found = int(outcome[top].sum())
    error = float(np.mean((odds - outcome) ** 2))
    baseline_error = float(np.mean((average - outcome) ** 2))
    by_luck = float(hypergeom.sf(found - 1, everyone, left, picked))
    useful = error < baseline_error and by_luck < LUCK
    levels = np.array([level_of(f"{chance:.2f}") for chance in odds])
    result = {
        "reason": None,
        "as_of": known.end.isoformat(),
        "horizon_days": HORIZON,
        "test": {
            "start": date.fromordinal(test_day).isoformat(),
            "end": known.end.isoformat(),
            "subscribers": everyone,
            "cancelled": left,
            "picked": picked,
            "found": found,
            "found_at_random": plain((Decimal(picked * left) / everyone).quantize(Decimal("0.1"))),
            "better_than_random": useful,
            "levels": {
                level: {
                    "subscribers": int((levels == level).sum()),
                    "cancelled": int(outcome[levels == level].sum()),
                }
                for level in LEVELS
            },
        },
        "already_ending": 0,
        "levels": dict.fromkeys(LEVELS, 0),
        "spread": [0] * BARS,
        "customers": [],
        "others": [],
    }
    if not useful:
        return result

    # Now that the test is done, its answers may be learned from as well.
    model = _fit([*before, test], [*answers, outcome], columns)
    current = snapshot(history, today, reach)
    inputs = matrix(current, columns)
    odds = model.predict_proba(inputs)[:, 1]
    # Somebody whose end date is already set has cancelled. That is no prediction.
    staying = np.zeros(len(history.names), dtype=bool)
    staying[history.customer[history.end == RUNNING]] = True
    ending = ~staying[current.customer]
    result["already_ending"] = int(ending.sum())
    odds[ending] = -1
    left = int((~ending).sum())
    chances = [f"{chance:.2f}" for chance in odds[~ending]]
    result["levels"] |= Counter(level_of(chance) for chance in chances)
    bars = Counter(min(BARS - 1, int(Decimal(chance) * BARS)) for chance in chances)
    result["spread"] = [bars[bar] for bar in range(BARS)]
    top = np.argsort(-odds, kind="stable")[: min(MAX_LISTED, left)]
    names = names_of(columns)
    listed = [
        {
            "customer_id": history.names[current.customer[at]],
            "chance": f"{odds[at]:.2f}",
            "plan": str(current.plan[at]) or None,
            "since": (known.end - timedelta(days=int(current.tenure[at]))).isoformat(),
            "reasons": _reasons(model, inputs, names, current, at, reach),
        }
        for at in top
    ]
    # The test is about the tenth with the highest chance, so that is the list of
    # people to talk to. The others are there for whoever wants to look further.
    tenth = -(-left // 10)
    result["customers"], result["others"] = listed[:tenth], listed[tenth:]
    return result
