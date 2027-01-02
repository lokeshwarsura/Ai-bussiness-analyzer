"""What is worth doing, and the figures that say so.

Written rules over figures that the screens show too. Every suggestion carries
the figures that triggered it and promises no effect. No match, no suggestion.
"""

from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from math import exp, lgamma, log
from typing import Literal

from pydantic import BaseModel, Field

from app.analytics.minimums import MINIMUMS
from app.analytics.routes import read_churn_risk, read_pairs, read_reviews
from app.analytics.runs import Kind, State
from app.core.numbers import ratio
from app.insights.dates import SharedDates
from app.metrics import marketing, sales
from app.metrics.customer_routes import read_lapsing
from app.metrics.figure import Figure, PeriodOut, Provenance, Unit
from app.metrics.routes import Dates, period_out
from app.metrics.sales import SalesFilter

MOST = 3
"""Suggestions for each rule. A longer list would not be a priority."""
NOTHING = "Nothing matches in this period."
NOTHING_AT_ALL = "Nothing matches in your data."
"""For what is worked out from all data, whatever period is chosen."""

COSTS_DO_NOT_FIT = (
    "Most of these sales cost more than they were sold for, which is a sign that the cost column "
    "means something else. Read the file again and say what it means."
)

OF_ALL_SALES = "discount_rate_all"
"""The one figure that is not about what the suggestion is about."""

RuleKey = Literal[
    "below_cost_discounted",
    "below_cost",
    "channel_below_spend",
    "overdue",
    "may_cancel",
    "unhappy_reviews",
    "bought_together",
]

RULES: dict[RuleKey, str] = {
    "below_cost_discounted": (
        "A category or product sold for less than it cost, with a discount above the average of "
        "all your sales."
    ),
    "below_cost": "A product sold for less than it cost, and larger discounts are not why.",
    "channel_below_spend": "A marketing channel that brought in less than was spent on it.",
    "overdue": "Customers who have not bought for longer than their usual gap.",
    "may_cancel": "Subscribers who are most likely to cancel, if the prediction passed its test.",
    "unhappy_reviews": (
        "A product with a larger share of unhappy reviews than your other products, beyond what "
        "luck would explain."
    ),
    "bought_together": "Two products that are bought together more often than by chance.",
}


class ActionLink(BaseModel):
    screen: Literal["sales", "marketing", "customers", "products"]
    product: str | None = None
    category: str | None = None


class Action(BaseModel):
    rule: RuleKey
    title: str
    evidence: list[Figure]
    link: ActionLink
    about: list[str] = Field(default_factory=list, exclude=True)
    """The names of what the evidence is about, for texts that quote it alone."""


class Rule(BaseModel):
    key: RuleKey
    looks_for: str
    found: int
    reason: str | None = None
    """Why it found nothing."""
    needs_upload: str | None = None
    waiting: bool = False
    """Its analysis is still running, so ask again in a moment."""
    can_start: Kind | None = None
    """Its analysis failed, or has not run for this data yet."""


class Actions(BaseModel):
    currency: str
    period: PeriodOut | None
    actions: list[Action]
    rules: list[Rule]


@dataclass(frozen=True)
class Found:
    actions: list[Action]
    reason: str | None = NOTHING
    needs_upload: str | None = None
    analysis: tuple[Kind, State] | None = None


def _figure(
    key: str,
    label: str,
    unit: Unit,
    value: Decimal | int,
    provenance: Provenance,
    currency: str | None = None,
) -> Figure:
    return Figure(
        key=key,
        label=label,
        unit=unit,
        currency=currency,
        value=Decimal(value),
        provenance=provenance,
    )


# --- Sold below cost ----------------------------------------------------------

Lost = tuple[Literal["category", "product"], sales.Loss]


def _below_cost(chosen: Dates) -> tuple[Found, Found]:
    """What was sold at a loss: with a discount above the average, and without."""
    db, organisation, period = chosen.context.db, chosen.context.organisation, chosen.period
    if period is None:
        missing = Found([], "Upload your sales to see this.", "sales")
        return missing, missing
    margin = sales.summary(db, organisation, period, chosen.data, SalesFilter())[-1]
    if margin.value is None:
        missing = Found([], margin.reason, margin.needs_upload)
        return missing, missing
    if sales.costs(db, organisation, period).do_not_fit:
        missing = Found([], COSTS_DO_NOT_FIT)
        return missing, missing
    average = sales.discount_rate(db, organisation, period, SalesFilter()).model_copy(
        update={"key": OF_ALL_SALES, "label": "Discount on all sales"}
    )

    def lost(dimension: Literal["category", "product"]) -> tuple[list[Lost], list[Lost]]:
        above: list[Lost] = []
        others: list[Lost] = []
        for loss in sales.losses(db, organisation, period, dimension, MINIMUMS.action_orders):
            rate, usual = loss.discount_rate, average.value
            larger = rate is not None and usual is not None and rate > usual
            (above if larger else others).append((dimension, loss))
        return above, others

    def suggest(rule: RuleKey, title: str, item: Lost) -> Action:
        dimension, loss = item
        only = SalesFilter(**{dimension: loss.key})
        found = sales.summary(db, organisation, period, chosen.data, only)
        figures = {figure.key: figure for figure in found}
        evidence = [figures["gross_profit"], figures["gross_margin"]]
        if rule == "below_cost":
            evidence = [figures["revenue"], *evidence]
        else:
            evidence += [sales.discount_rate(db, organisation, period, only), average]
        link = ActionLink(screen="sales", **{dimension: loss.key})
        return Action(
            rule=rule,
            title=f"{title} {loss.name}",
            evidence=evidence,
            link=link,
            about=[loss.name],
        )

    categories, _ = lost("category")
    products, others = lost("product")
    check = "Check the price and the cost of"
    full_price = Found([suggest("below_cost", check, item) for item in others[:MOST]])
    if average.value is None:
        return Found([], average.reason, average.needs_upload), full_price
    discounted = [*categories, *products][:MOST]
    less = "Give smaller discounts on"
    return Found([suggest("below_cost_discounted", less, item) for item in discounted]), full_price


# --- The other rules ----------------------------------------------------------


def _channels(chosen: Dates) -> Found:
    context, period, data = chosen.context, chosen.period, chosen.data
    listed = marketing.channels(context.db, context.organisation, period, 200, 0)
    if period is None or data is None or listed.reason:
        return Found([], listed.reason, listed.needs_upload)
    days = (min(period.end, data.end) - max(period.start, data.start)).days + 1
    if days < MINIMUMS.action_marketing_days:
        reason = f"This needs {MINIMUMS.action_marketing_days} days of marketing."
        return Found([], f"{reason} This period has {days}.")
    if all(channel.attributed_revenue is None for channel in listed.channels):
        reason = "None of this spend has attributed revenue recorded."
        return Found([], f"{reason} Add it to your Marketing upload.", "marketing")
    # Rows without revenue could be the ones that brought something in.
    losing = [
        channel
        for channel in listed.channels
        if channel.revenue_complete
        and channel.days >= MINIMUMS.action_marketing_days
        and channel.return_on_ad_spend is not None
        and channel.return_on_ad_spend < 1
    ]
    losing.sort(key=lambda item: (item.attributed_revenue or 0) - item.spend)
    actions = []
    for channel in losing[:MOST]:
        figures = marketing.summary(
            context.db, context.organisation, period, data, channel=channel.channel
        )
        actions.append(
            Action(
                rule="channel_below_spend",
                title=f"Review what you spend on {channel.channel}",
                evidence=[figure for figure in figures if figure.key != "clicks"],
                link=ActionLink(screen="marketing"),
                about=[channel.channel],
            )
        )
    return Found(actions)


def _overdue(chosen: Dates) -> Found:
    late = read_lapsing(chosen, sort="revenue", limit=1, offset=0)
    if late.reason or not late.total or late.revenue is None:
        return Found([], late.reason or NOTHING, late.needs_upload)
    who = "1 customer who is" if late.total == 1 else f"{late.total:,} customers who are"
    evidence = [
        _figure("overdue_customers", "Overdue customers", "count", late.total, late.provenance),
        _figure(
            "overdue_revenue",
            "What they have brought in so far",
            "money",
            late.revenue,
            late.provenance,
            late.currency,
        ),
    ]
    action = Action(
        rule="overdue",
        title=f"Contact {who} overdue",
        evidence=evidence,
        link=ActionLink(screen="customers"),
    )
    return Found([action])


def _may_cancel(chosen: SharedDates) -> Found:
    risk = read_churn_risk(chosen.context, limit=1, offset=0)
    if risk.reason or not risk.total or risk.test is None:
        analysis = ("churn_risk", risk.state)
        return Found([], risk.reason or NOTHING_AT_ALL, risk.needs_upload, analysis)
    test, origin = risk.test, risk.provenance
    who = "1 subscriber" if risk.total == 1 else f"{risk.total:,} subscribers"
    evidence = [
        _figure("may_cancel", "Subscribers most likely to cancel", "count", risk.total, origin),
        _figure(
            "cancelled_of_picked",
            "Cancelled in the test, of those it picked",
            "ratio",
            ratio(test.found, test.picked),
            origin,
        ),
        _figure(
            "cancelled_of_all",
            "Cancelled in the test, of all subscribers",
            "ratio",
            ratio(test.cancelled, test.subscribers),
            origin,
        ),
    ]
    action = Action(
        rule="may_cancel",
        title=f"Talk to {who} before they cancel",
        evidence=evidence,
        link=ActionLink(screen="customers"),
    )
    return Found([action])


def beyond_luck(
    unhappy: int, reviews: int, *, others_unhappy: int, others: int, products: int = 1
) -> bool:
    """Whether this many unhappy reviews would be a rare accident if the product
    were like the others: less than 1 in 20 that any of the products gets there."""
    # One of each is added, so that others without unhappy reviews prove nothing.
    usual = (others_unhappy + 1) / (others + 2)

    def exactly(count: int) -> float:
        ways = lgamma(reviews + 1) - lgamma(count + 1) - lgamma(reviews - count + 1)
        return exp(ways + count * log(usual) + (reviews - count) * log(1 - usual))

    if unhappy <= usual * reviews:
        return False
    return sum(exactly(count) for count in range(unhappy, reviews + 1)) * products < 0.05


def _unhappy(chosen: SharedDates) -> Found:
    found = read_reviews(chosen.context)
    if found.reason:
        return Found([], found.reason, found.needs_upload, ("review_themes", found.state))
    all_judged = found.happy + found.mixed + found.unhappy
    known = [item for item in found.products if item.judged >= MINIMUMS.action_reviews]
    actions = []
    for item in known:
        others, others_unhappy = all_judged - item.judged, found.unhappy - item.unhappy
        if others < MINIMUMS.action_reviews or not beyond_luck(
            item.unhappy,
            item.judged,
            others_unhappy=others_unhappy,
            others=others,
            products=len(known),
        ):
            continue
        origin = found.provenance
        name = item.name or item.product
        evidence = [
            _figure(
                "unhappy_share",
                "Unhappy, of its reviews",
                "ratio",
                ratio(item.unhappy, item.judged),
                origin,
            ),
            _figure(
                "unhappy_share_others",
                "Unhappy, of all other reviews",
                "ratio",
                ratio(others_unhappy, others),
                origin,
            ),
            _figure("reviews", "Its reviews", "count", item.judged, origin),
        ]
        actions.append(
            Action(
                rule="unhappy_reviews",
                title=f"Find out why customers are unhappy with {name}",
                evidence=evidence,
                link=ActionLink(screen="products"),
                about=[name],
            )
        )
    return Found(actions, NOTHING_AT_ALL)


def _together(chosen: Dates) -> Found:
    found = read_pairs(chosen, limit=MOST, offset=0)
    if found.reason:
        return Found([], found.reason, found.needs_upload)
    actions = []
    for pair in found.pairs:
        first, second = pair.first_name or pair.first, pair.second_name or pair.second
        share = pair.share_of_first
        if pair.share_of_second > share:
            first, second, share = second, first, pair.share_of_second
        origin = found.provenance
        evidence = [
            _figure("orders_with_both", "Orders with both", "count", pair.together, origin),
            _figure("by_chance", "Expected by chance", "count", pair.by_chance, origin),
            _figure(
                "also_bought", f"Of the orders with {first}, also {second}", "ratio", share, origin
            ),
        ]
        actions.append(
            Action(
                rule="bought_together",
                title=f"Show {second} next to {first}",
                evidence=evidence,
                link=ActionLink(screen="products"),
                about=[first, second],
            )
        )
    return Found(actions)


def actions(chosen: SharedDates) -> Actions:
    discounted, below_cost = _below_cost(chosen.sales)
    others: dict[RuleKey, Callable[[], Found]] = {
        "channel_below_spend": lambda: _channels(chosen.marketing),
        "overdue": lambda: _overdue(chosen.sales),
        "may_cancel": lambda: _may_cancel(chosen),
        "unhappy_reviews": lambda: _unhappy(chosen),
        "bought_together": lambda: _together(chosen.sales),
    }
    found: dict[RuleKey, Found] = {
        "below_cost_discounted": discounted,
        "below_cost": below_cost,
        **{key: read() for key, read in others.items()},
    }
    analyses = {key: result.analysis or (None, None) for key, result in found.items()}
    shown = {key: result.actions[:MOST] for key, result in found.items()}
    return Actions(
        currency=chosen.context.organisation.currency,
        period=period_out(chosen.period),
        actions=[action for key in RULES for action in shown[key]],
        rules=[
            Rule(
                key=key,
                looks_for=text,
                found=len(shown[key]),
                reason=None if shown[key] else found[key].reason,
                needs_upload=None if shown[key] else found[key].needs_upload,
                waiting=analyses[key][1] == "waiting",
                can_start=(
                    analyses[key][0] if analyses[key][1] in ("not_started", "failed") else None
                ),
            )
            for key, text in RULES.items()
        ],
    )
