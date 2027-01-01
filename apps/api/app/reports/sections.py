"""What goes into a report. No calculation happens in this file.

Every value comes from the function that answers the screen, called with the
report's dates. A report can therefore never have a figure of its own. The
assistant looks things up in the same sections, so neither can it.
"""

from collections.abc import Iterable
from datetime import datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.analytics.routes import (
    Forecast,
    ReviewThemes,
    read_churn_risk,
    read_forecast,
    read_pairs,
    read_reviews,
)
from app.insights.actions import OF_ALL_SALES, actions
from app.insights.dates import SharedDates
from app.metrics.customer_routes import (
    LimitsOut,
    read_churn,
    read_customer_summary,
    read_lapsing,
    read_segments,
)
from app.metrics.customers import SegmentKey
from app.metrics.figure import Figure, Provenance
from app.metrics.marketing_routes import read_channels, read_marketing
from app.metrics.routes import (
    Breakdown,
    Dates,
    Scope,
    read_breakdown,
    read_over_time,
    read_summary,
)
from app.metrics.sales import Dimension, SalesFilter
from app.organisations.context import OrgContext
from app.reports import amounts
from app.reports.document import MISSING, Column, Document, Evidence, Group, Section, Table

MOST_ROWS = 5_000

SEGMENTS: dict[SegmentKey, str] = {
    "best": "Best",
    "regular": "Regular",
    "new": "New",
    "occasional": "Occasional",
    "slipping": "Slipping away",
    "quiet": "Quiet",
}
GROUPS: dict[Dimension, str] = {
    "category": "Categories",
    "region": "Regions",
    "channel": "Sales channels",
    "campaign": "Campaigns",
    "salesperson": "Salespeople",
    "payment_method": "Payment methods",
    "customer_type": "Customer types",
}
OWN_DAYS = "This does not follow the chosen dates. It covers {days}."


def build(chosen: SharedDates, now: datetime) -> Document:
    organisation = chosen.context.organisation
    words = Words(organisation.currency)
    return Document(
        company=organisation.name,
        currency=organisation.currency,
        is_demo=organisation.is_demo,
        start=chosen.period.start if chosen.period else None,
        end=chosen.period.end if chosen.period else None,
        made_at=now.astimezone(ZoneInfo(organisation.timezone)),
        timezone=organisation.timezone,
        sections=[
            _sales(chosen),
            _products(chosen),
            customers(chosen.sales, words),
            subscriptions(chosen.context, words),
            reviews(chosen.context, words),
            forecast(chosen.context, words),
            marketing(chosen.marketing, words),
            suggestions(chosen, words),
        ],
    )


class Words:
    """Values inside a sentence, written with the company's currency."""

    def __init__(self, currency: str) -> None:
        self.currency = currency

    def money(self, value: Decimal) -> str:
        return amounts.written(value, "money", self.currency)

    def count(self, value: Decimal | int) -> str:
        return amounts.written(value, "count", self.currency)

    def percent(self, value: Decimal) -> str:
        return amounts.written(value, "ratio", self.currency)

    def plural(self, number: int, one: str, many: str | None = None) -> str:
        return amounts.plural(number, one, many or f"{one}s", self.currency)

    def figure(self, figure: Figure) -> str:
        if figure.value is None:
            return MISSING
        return amounts.written(figure.value, figure.unit, figure.currency or self.currency)


def _own_days(origin: Provenance) -> list[str]:
    if origin.period is None:
        return []
    return [OWN_DAYS.format(days=amounts.between(origin.period.start, origin.period.end))]


# --- Sales and products -------------------------------------------------------


def _scope(chosen: SharedDates) -> Scope:
    dates = chosen.sales
    return Scope(dates.context, dates.data, dates.period, SalesFilter())


def _sales(chosen: SharedDates) -> Section:
    scope = _scope(chosen)
    figures = read_summary(scope).figures
    groups = [
        breakdown(read_breakdown(dimension, scope, limit=MOST_ROWS, offset=0), title, figures[0])
        for dimension, title in GROUPS.items()
    ]
    return Section("Sales", figures, [over_time(scope, figures[0]), *groups])


def over_time(scope: Scope, revenue: Figure) -> Table:
    time = read_over_time(scope)
    notes = []
    if any(item.partial for item in time.buckets):
        notes.append(f"The first or last {time.grain} is not complete in this period.")
    if time.buckets and time.whole_orders:
        orders = amounts.plural(time.whole_orders, "order was", "orders were", time.currency)
        notes.append(f"{orders} uploaded without products and left out.")
    return Table(
        title="Revenue over time",
        columns=[
            Column("From", "date"),
            Column("To", "date"),
            Column("Revenue", "money"),
            Column("Orders", "count"),
        ],
        rows=[(item.start, item.end, item.revenue, item.orders) for item in time.buckets],
        total=len(time.buckets),
        origin=revenue.provenance,
        notes=notes,
        reason=None if time.buckets else revenue.reason,
        chart=(0, 2),
        names=2,
    )


def breakdown(found: Breakdown, title: str, revenue: Figure) -> Table:
    product = found.dimension == "product"
    notes = []
    if any(group.gross_profit is not None and not group.fully_costed for group in found.groups):
        notes.append("Where the costs are not complete, profit covers only the lines with a cost.")
    if any(not group.quantity_complete for group in found.groups):
        notes.append("Quantities leave out orders that were uploaded without products.")
    if found.groups and found.whole_orders:
        orders = amounts.plural(found.whole_orders, "order was", "orders were", found.currency)
        notes.append(
            f"{orders} uploaded without products. They are not in this table, and the shares are "
            "of the other sales."
        )
    if found.not_comparable:
        notes.append(found.not_comparable)
    return Table(
        title=title,
        columns=[
            Column(found.dimension.replace("_", " ").capitalize()),
            *([Column("Product ID", only_in_workbook=True)] if product else []),
            Column("Revenue", "money"),
            Column("On the period before", "change"),
            Column("Share of revenue", "ratio"),
            Column("Orders", "count", only_in_workbook=True),
            Column("Quantity", "count"),
            Column("Gross profit", "money"),
            Column("Gross margin", "ratio"),
            Column("Costs", only_in_workbook=True),
        ],
        rows=[
            (
                group.name or group.key or "Not recorded",
                *([group.key or "Not recorded"] if product else []),
                group.revenue,
                group.change,
                group.share,
                group.orders,
                group.quantity,
                group.gross_profit,
                group.gross_margin,
                _costs(group.gross_profit, group.fully_costed),
            )
            for group in found.groups
        ],
        total=found.total if found.groups else 0,
        origin=found.provenance or revenue.provenance,
        notes=notes,
        reason=found.reason,
    )


def _costs(profit: Decimal | None, complete: bool) -> str | None:
    if profit is None:
        return None
    return "Complete" if complete else "Some lines have no cost"


def _products(chosen: SharedDates) -> Section:
    scope = _scope(chosen)
    revenue = read_summary(scope).figures[0]
    products = breakdown(
        read_breakdown("product", scope, limit=MOST_ROWS, offset=0), "Performance", revenue
    )
    return Section("Products", [], [products, pairs(chosen.sales)])


def pairs(dates: Dates, rows: int = MOST_ROWS) -> Table:
    found = read_pairs(dates, limit=rows, offset=0)
    return Table(
        title="Bought together",
        columns=[
            Column("Product"),
            Column("Bought with"),
            Column("Orders with both", "count"),
            Column("Expected by chance", "count"),
            Column("Of orders with the first", "whole_ratio"),
            Column("Of orders with the second", "whole_ratio"),
        ],
        rows=[
            (
                pair.first_name or pair.first,
                pair.second_name or pair.second,
                pair.together,
                pair.by_chance,
                pair.share_of_first,
                pair.share_of_second,
            )
            for pair in found.pairs
        ],
        total=found.total,
        origin=found.provenance,
        reason=found.reason,
        names=2,
    )


# --- Customers and subscriptions ----------------------------------------------


def _rule(key: SegmentKey, limits: LimitsOut, words: Words) -> str:
    recent, quiet = (words.plural(days, "day") for days in (limits.recent_days, limits.quiet_days))
    low, high = (
        words.plural(number, "purchase") for number in (limits.purchases_low, limits.purchases_high)
    )
    amount = words.money(limits.revenue_high)
    return {
        "new": f"First purchase in the last {recent}",
        "best": f"Bought in the last {recent}, more than {high} and over {amount}",
        "slipping": f"Nothing for over {quiet}, but more than {low} or over {amount}",
        "quiet": f"Nothing for over {quiet}, at most {low} and {amount}",
        "regular": f"Bought in the last {quiet}, more than {low}",
        "occasional": f"Bought in the last {quiet}, at most {low}",
    }[key]


def customers(dates: Dates, words: Words, rows: int = MOST_ROWS) -> Section:
    found = read_segments(dates)
    limits = found.limits
    seen = found.provenance.period
    segments = Table(
        title="Segments",
        columns=[
            Column("Segment"),
            Column("Rule"),
            Column("Customers", "count"),
            Column("Share of customers", "ratio"),
            Column("Revenue", "money"),
            Column("Share of revenue", "ratio"),
        ],
        rows=[
            (
                SEGMENTS[row.key],
                _rule(row.key, limits, words),
                row.customers,
                row.share,
                row.revenue,
                row.revenue_share,
            )
            for row in found.segments
            if limits
        ],
        total=len(found.segments),
        origin=found.provenance,
        notes=(
            [f"This counts every purchase from {amounts.between(seen.start, seen.end)}."]
            if seen
            else []
        ),
        reason=found.reason,
    )
    late = read_lapsing(dates, sort="revenue", limit=rows, offset=0)
    notes = []
    if late.total and late.revenue is not None:
        have = "customer has" if late.total == 1 else "customers have"
        notes.append(
            f"{words.count(late.total)} {have} not bought for longer than their usual gap. "
            f"So far they brought in {words.money(late.revenue)}."
        )
    if late.subscribers_left_out:
        notes.append(
            f"{words.count(late.subscribers_left_out)} more have a running subscription, so they "
            "are not listed."
        )
    overdue = Table(
        title="Away longer than usual",
        columns=[
            Column("Customer"),
            Column("Why"),
            Column("Last purchase", "date"),
            Column("Purchases", "count"),
            Column("Revenue", "money"),
        ],
        rows=[
            (row.customer_id, row.why, row.last_purchase, row.purchases, row.revenue)
            for row in late.customers
        ],
        total=late.total,
        origin=late.provenance,
        notes=notes,
        reason=late.reason or (None if late.total else "Every customer is within their usual gap."),
        people=True,
    )
    return Section("Customers", read_customer_summary(dates).figures, [segments, overdue])


def subscriptions(context: OrgContext, words: Words, rows: int = MOST_ROWS) -> Section:
    churn = read_churn(context)
    if churn.known_until is None:
        return Section("Subscriptions", tables=[Table("Churn", reason=churn.figures[0].reason)])
    latest = churn.figures[-1]
    months = Table(
        title="Churn by month",
        columns=[
            Column("Month from", "date"),
            Column("Subscribers", "count"),
            Column("Cancelled", "count"),
            Column("Churn", "ratio"),
        ],
        rows=[
            (month.month, month.subscribers, month.cancelled, month.rate)
            for month in reversed(churn.months)
        ],
        total=len(churn.months),
        origin=latest.provenance,
        reason=None if churn.months else latest.reason,
    )
    risk = read_churn_risk(context, limit=rows, offset=0)
    notes = []
    if risk.test:
        test = risk.test
        notes.append(
            f"Tested on {amounts.between(test.start, test.end)}, which it had not seen: "
            f"{words.count(test.found)} of the {words.plural(test.picked, 'subscriber')} it picked "
            f"cancelled within {risk.horizon_days} days. Picking the same number at random finds "
            f"{words.count(test.found_at_random)} on average."
        )
    if risk.already_ending:
        have = "subscriber has" if risk.already_ending == 1 else "subscribers have"
        notes.append(
            f"{words.count(risk.already_ending)} {have} an end date already, so they are not "
            "listed."
        )
    may_cancel = Table(
        title="Who may cancel next",
        columns=[
            Column("Customer"),
            Column("Estimated chance", "whole_ratio"),
            Column("Why"),
        ],
        rows=[
            (row.customer_id, row.chance, " ".join(row.reasons) or "No single fact stands out")
            for row in risk.customers
        ],
        total=risk.total,
        origin=risk.provenance,
        notes=notes,
        reason=risk.reason,
        people=True,
    )
    known = f"Subscriptions are known up to {amounts.day(churn.known_until)}, their own last day."
    return Section("Subscriptions", churn.figures, [months, may_cancel], [known])


# --- Reviews ------------------------------------------------------------------


def reviews(context: OrgContext, words: Words) -> Section:
    found = read_reviews(context)
    if found.reason:
        return Section("Reviews", tables=[Table("What customers write", reason=found.reason)])
    moods = Table(
        title="What customers write",
        columns=[Column("Mood"), Column("Reviews", "count"), Column("Share", "ratio")],
        rows=[
            ("Happy", found.happy, found.happy_share),
            ("Mixed", found.mixed, found.mixed_share),
            ("Unhappy", found.unhappy, found.unhappy_share),
        ],
        total=3,
        origin=found.provenance,
        notes=list(_judged(found, words)),
    )
    lists = (
        ("Unhappy", found.unhappy, found.unhappy_themes),
        ("Happy", found.happy, found.happy_themes),
    )
    themes = [
        (mood, theme.term, theme.reviews, theme.share)
        for mood, _, listed in lists
        for theme in listed
    ]
    words_used = Table(
        title="Words that stand out",
        columns=[
            Column("In reviews that are"),
            Column("Words"),
            Column("Reviews", "count"),
            Column("Share of those reviews", "ratio"),
        ],
        rows=themes,
        total=len(themes),
        origin=found.provenance,
        reason=None if themes else "No words stand out.",
        names=2,
    )
    scale = f" out of {found.rating_scale}" if found.rating_scale else ""
    products = Table(
        title="Reviews by product",
        columns=[
            Column("Product"),
            Column("Reviews", "count"),
            Column(f"Average rating{scale}", "count"),
            Column("Unhappy", "count"),
            Column("Share unhappy", "ratio"),
        ],
        rows=[
            (
                item.name or item.product,
                item.reviews,
                item.average_rating,
                item.unhappy,
                item.unhappy_share,
            )
            for item in found.products[:MOST_ROWS]
        ],
        total=found.reviewed_products,
        origin=found.provenance,
    )
    return Section(
        "Reviews", tables=[moods, words_used, products], notes=_own_days(found.provenance)
    )


def _judged(found: ReviewThemes, words: Words) -> Iterable[str]:
    reviews = words.plural(found.reviews, "review")
    if found.rated == found.reviews:
        have = f"All {reviews} have a rating"
    else:
        have = f"{words.count(found.rated)} of the {reviews} have a rating that can be used"
    yield f"{have}, which decides whether they are happy, mixed or unhappy."
    if found.unclear_ratings:
        yield (
            f"{words.plural(found.unclear_ratings, 'rating')} could not be used, because they are "
            "above 10 or it is not clear whether they are out of 5 or out of 10."
        )
    if found.estimated:
        text = f"{words.count(found.estimated)} were judged by their words, which is an estimate."
        if found.compared:
            text += (
                " On reviews with both, the words and the rating agreed "
                f"{words.count(found.agreed)} of {words.count(found.compared)} times."
            )
        yield text
    if found.not_judged:
        yield f"{words.count(found.not_judged)} could not be judged."


# --- Forecast -----------------------------------------------------------------


def forecast(context: OrgContext, words: Words) -> Section:
    found = read_forecast(context)
    title = "Expected revenue"
    if found.reason or found.total is None or found.test is None or not found.weeks:
        table = Table(title, origin=found.provenance, reason=found.reason or MISSING)
        return Section("Forecast", tables=[table])
    first, last, total = found.weeks[0], found.weeks[-1], found.total
    weeks = [(week.start, week.end, week.expected, week.low, week.high) for week in found.weeks]
    estimates = [Column(name, "estimate") for name in ("Expected", "Likely from", "Likely to")]
    all_weeks = f"All {words.plural(len(weeks), 'week')}"
    expected = Table(
        title=title,
        columns=[Column("Weeks"), Column("From", "date"), Column("To", "date"), *estimates],
        rows=[
            (all_weeks, first.start, last.end, total.expected, total.low, total.high),
            *((f"Week {number}", *week) for number, week in enumerate(weeks, 1)),
        ],
        total=len(weeks) + 1,
        origin=found.provenance,
        notes=list(_accuracy(found, words)),
        names=3,
    )
    tests = Table(
        title="Tests on earlier weeks",
        columns=[
            Column("From", "date"),
            Column("To", "date"),
            Column("Forecast", "estimate"),
            Column("Sold", "money"),
            Column("Off by", "change"),
        ],
        rows=[
            (item.start, item.end, item.expected, item.actual, item.difference)
            for item in reversed(found.test.rounds)
        ],
        total=len(found.test.rounds),
        origin=found.provenance,
        names=2,
    )
    return Section("Forecast", tables=[expected, tests])


def _accuracy(found: Forecast, words: Words) -> Iterable[str]:
    test = found.test
    if test is None:
        return
    names = {method.key: method.name for method in test.methods}
    used, tests = names.get(found.method or "", ""), words.plural(len(test.rounds), "test")
    if found.better:
        yield (
            f"Worked out with “{used}”. In {tests} on earlier weeks, its forecasts of single weeks "
            f"were off by {words.percent(test.error)} of what was sold. The best simple rule, "
            f"“{names.get(test.simple, '')}”, was off by {words.percent(test.simple_error)}."
        )
    else:
        yield (
            f"No method was clearly better than a simple rule in {tests} on earlier weeks, so this "
            f"uses the simple rule “{used}”. Its forecasts of single weeks were off by "
            f"{words.percent(test.error)} of what was sold."
        )
    if test.too_low == len(test.rounds):
        yield "The total was too low in every test, so expect more than this."
    elif test.too_high == len(test.rounds):
        yield "The total was too high in every test, so expect less than this."
    else:
        yield (
            f"The total was too low in {words.plural(test.too_low, 'test')} and too high in "
            f"{words.plural(test.too_high, 'test')}."
        )
    yield (
        f"The range is as wide as 8 in 10 of those errors. Ranges made this way held "
        f"{words.count(test.inside)} of the {words.plural(test.weeks, 'week')} tested."
    )
    if found.gap:
        yield (
            f"There are no orders from {amounts.between(found.gap.start, found.gap.end)}, so the "
            "weeks before are not used."
        )


# --- Marketing and suggestions ------------------------------------------------


def marketing(dates: Dates, words: Words) -> Section:
    summary = read_marketing(dates)
    if summary.data is None:
        reason = summary.figures[0].reason
        return Section("Marketing", tables=[Table("By channel", reason=reason)])
    credited = next(item.value for item in summary.figures if item.key == "attributed_revenue")
    notes = []
    if credited is not None:
        notes.append(
            "Attributed revenue is what your files credit to a channel. It is not known which "
            "orders that is about, and two channels can both count the same one."
        )
        if summary.sold is not None:
            notes.append(
                f"Your files credit {words.money(credited)} to these channels, but all your orders "
                f"in this period come to {words.money(summary.sold)}. That is more than you sold, "
                "so the real return is lower."
            )
    found = read_channels(dates, limit=MOST_ROWS, offset=0)
    channels = Table(
        title="By channel",
        columns=[
            Column("Channel"),
            Column("Spend", "money"),
            Column("Share of spend", "ratio"),
            Column("Clicks", "count"),
            Column("Attributed revenue", "money"),
            Column("Return", "multiple"),
            Column("Return covers, of its spend", "ratio", only_in_workbook=True),
        ],
        rows=[
            (
                item.channel,
                item.spend,
                item.share,
                item.clicks,
                item.attributed_revenue,
                item.return_on_ad_spend,
                item.coverage if item.coverage is not None else _covers_all(item),
            )
            for item in found.channels
        ],
        total=0 if found.reason else found.total,
        origin=found.provenance,
        notes=(
            ["Some rows have no attributed revenue. Their spend is not in the return."]
            if any(item.coverage is not None for item in found.channels)
            else []
        ),
        reason=found.reason,
    )
    return Section("Marketing", summary.figures, [channels], notes)


def _covers_all(item) -> Decimal | None:
    return None if item.return_on_ad_spend is None else Decimal(1)


def suggestions(chosen: SharedDates, words: Words) -> Section:
    found = actions(chosen).actions
    rows = [
        (
            action.title,
            "; ".join(f"{item.label}: {words.figure(item)}" for item in action.evidence),
        )
        for action in found
    ]
    table = Table(
        title="What is worth doing",
        columns=[Column("Suggestion"), Column("Because")],
        rows=rows,
        total=len(rows),
        notes=["Each comes from a written rule, with the figures that triggered it."],
        reason=None if rows else "None of the rules found something in this period.",
    )
    groups = [
        Group(
            action.title,
            [
                Evidence(item, () if item.key == OF_ALL_SALES else tuple(action.about))
                for item in action.evidence
            ],
        )
        for action in found
    ]
    return Section("Suggestions", tables=[table], groups=groups)
