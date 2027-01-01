"""What the assistant can look up. It can only read, and only this company.

Each look-up is a part of a report, so it gives what the screens give. Rows
that are about one customer stay here.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import date
from typing import Any

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.assistant.facts import Facts, LookUp, Screen, neutral
from app.insights.dates import SharedDates, shared_dates
from app.metrics.period import Preset
from app.metrics.routes import Scope, period_out, read_breakdown, read_summary
from app.metrics.sales import Dimension, GroupSort, SalesFilter
from app.organisations.context import OrgContext
from app.reports import sections
from app.reports.document import Section, Table, clean

NOT_RECORDED = "Not recorded"
MOST_ROWS = 25
MOST_BUCKETS = 100
TITLES: dict[Dimension, str] = {**sections.GROUPS, "product": "Products"}
_ON_SCREEN: dict[Dimension, str] = {
    "product": "product",
    "category": "category",
    "region": "region",
    "channel": "sales channel",
    "campaign": "campaign",
    "salesperson": "salesperson",
    "payment_method": "payment method",
    "customer_type": "customer type",
}


Limits = dict[Dimension, tuple[str, str]]


class NotPossible(Exception):
    """Why a look-up cannot be done, for the model."""


class _Nothing(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _Dates(_Nothing):
    period: Preset = Field(
        "last_12_months",
        description="Counted back from the last day of the data. For other dates use custom.",
    )
    start: date | None = Field(None, description="First day as YYYY-MM-DD, with period custom.")
    end: date | None = Field(None, description="Last day as YYYY-MM-DD, with period custom.")


class _Only(_Dates):
    product: str | None = Field(None, description="Only this product, by name or ID.")
    category: str | None = Field(None, description="Only this category.")
    region: str | None = Field(None, description="Only this region.")
    channel: str | None = Field(None, description="Only this sales channel.")
    campaign: str | None = Field(None, description="Only this campaign.")
    salesperson: str | None = Field(None, description="Only sales by this person of the company.")
    payment_method: str | None = Field(None, description="Only sales paid in this way.")
    customer_type: str | None = Field(None, description="Only this type of customer.")


class _By(_Only):
    by: Dimension = Field(description="What to group by.")
    sort: GroupSort = Field("revenue", description="What comes first. Highest first, except margin")
    search: str | None = Field(None, description="Only names that contain this.", max_length=200)
    rows: int = Field(10, ge=1, le=MOST_ROWS, description="How many rows to return.")


class _Search(_Nothing):
    search: str | None = Field(None, description="Only names that contain this.", max_length=200)


class _DatedSearch(_Dates, _Search):
    pass


# --- The look-ups themselves --------------------------------------------------


def _chosen(context: OrgContext, asked: _Dates) -> SharedDates:
    return shared_dates(context, asked.period, asked.start, asked.end)


def _scope(chosen: SharedDates, asked: _Only) -> tuple[Scope, Limits]:
    dates = chosen.sales
    everything = Scope(dates.context, dates.data, dates.data, SalesFilter())
    only = {
        kind: _find(everything, kind, wanted)
        for kind in TITLES
        if (wanted := getattr(asked, kind)) is not None and dates.data
    }
    filters = SalesFilter(**{kind: key for kind, (_, key) in only.items()})
    return Scope(dates.context, dates.data, dates.period, filters), only


def _find(scope: Scope, kind: Dimension, wanted: str) -> tuple[str, str]:
    """The name and the key of what the model means."""
    if wanted.casefold() == NOT_RECORDED.casefold():
        return NOT_RECORDED, ""
    start = wanted.removesuffix("…")  # it saw a name that was cut
    found = read_breakdown(kind, scope, limit=200, offset=0, search=start or None).groups
    named = [(item.name or item.key, item.key) for item in found if item.key]
    exact = [
        item
        for item in named
        if any(neutral(text).casefold() == wanted.casefold() for text in item)
    ]
    # Products can share a name. An ID is always one product.
    exact = [item for item in exact if item[1].casefold() == wanted.casefold()] or exact
    if len(exact) == 1:
        return exact[0]
    if exact:
        ids = ", ".join(f'"{neutral(key)}"' for _, key in exact[:MOST_ROWS])
        raise NotPossible(
            f"More than one {_ON_SCREEN[kind]} has this name. Use one of these IDs: {ids}."
        )
    message = f'There is no {_ON_SCREEN[kind]} called "{neutral(wanted)}".'
    if named:
        close = ", ".join(f'"{neutral(name)}"' for name, _ in named[:MOST_ROWS])
        message += f" These names contain it: {close}."
    raise NotPossible(f"{message} The look-up sales_by lists the names.")


def _matching(table: Table, search: str | None) -> Table:
    if not search or not table.rows:
        return table
    rows = [
        row
        for row in table.rows
        if any(search.casefold() in str(cell).casefold() for cell in row[: table.names])
    ]
    reason, notes = None if rows else f"Nothing here matches “{search}”.", table.notes
    if table.total > len(table.rows):
        searched = f"the first {len(table.rows):,} of {table.total:,} rows"
        if rows:
            notes = [*notes, f"Only {searched} were searched for “{search}”."]
        else:
            reason = f"Nothing matches “{search}” in {searched}. The others were not searched."
    return replace(table, rows=rows, total=len(rows), reason=reason, notes=notes)


Found = tuple[Section, LookUp, int]


def _dated(title: str, screen: Screen, chosen: SharedDates, only: Limits | None = None) -> LookUp:
    return LookUp(title, screen, period_out(chosen.period), only or {})


def _searched(source: LookUp, search: str | None) -> LookUp:
    return replace(source, search=clean(search)) if search else source


def _sales_figures(context: OrgContext, asked: _Only, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    scope, only = _scope(chosen, asked)
    section = Section("Sales", read_summary(scope).figures)
    return section, _dated("Sales figures", "sales", chosen, only), 0


def _sales_over_time(context: OrgContext, asked: _Only, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    scope, only = _scope(chosen, asked)
    table = sections.over_time(scope, read_summary(scope).figures[0])
    source = _dated("Sales over time", "sales", chosen, only)
    return Section("Sales", tables=[table]), source, MOST_BUCKETS


def _sales_by(context: OrgContext, asked: _By, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    scope, only = _scope(chosen, asked)
    found = read_breakdown(
        asked.by, scope, limit=asked.rows, offset=0, search=asked.search, sort=asked.sort
    )
    table = sections.breakdown(found, TITLES[asked.by], read_summary(scope).figures[0])
    screen = "products" if asked.by == "product" and not only else "sales"
    source = _dated(f"Sales by {_ON_SCREEN[asked.by]}", screen, chosen, only)
    return Section("Sales", tables=[table]), _searched(source, asked.search), asked.rows


def _customers(context: OrgContext, asked: _Dates, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    section = sections.customers(chosen.sales, words, rows=1)
    return section, _dated("Customers", "customers", chosen), MOST_ROWS


def _subscriptions(context: OrgContext, asked: _Nothing, words: sections.Words) -> Found:
    section = sections.subscriptions(context, words, rows=1)
    return section, LookUp("Subscriptions", "customers"), MOST_ROWS


def _reviews(context: OrgContext, asked: _Search, words: sections.Words) -> Found:
    section = sections.reviews(context, words)
    source = LookUp("Reviews", "products")
    if asked.search and len(section.tables) > 1:
        # The other tables are about all products, so they say nothing about this one.
        found = _matching(section.tables[-1], asked.search)
        return replace(section, tables=[found]), _searched(source, asked.search), MOST_ROWS
    return section, source, MOST_ROWS


def _bought_together(context: OrgContext, asked: _DatedSearch, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    table = _matching(sections.pairs(chosen.sales), asked.search)
    source = _dated("Bought together", "products", chosen)
    return Section("Products", tables=[table]), _searched(source, asked.search), 10


def _forecast(context: OrgContext, asked: _Nothing, words: sections.Words) -> Found:
    return sections.forecast(context, words), LookUp("Forecast", "forecast"), MOST_ROWS


def _marketing(context: OrgContext, asked: _Dates, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    section = sections.marketing(chosen.marketing, words)
    return section, _dated("Marketing", "marketing", chosen), MOST_ROWS


def _suggestions(context: OrgContext, asked: _Dates, words: sections.Words) -> Found:
    chosen = _chosen(context, asked)
    section = sections.suggestions(chosen, words)
    if section.groups:  # the table has the same in sentences, without their origin
        notes = [note for table in section.tables for note in table.notes]
        section = replace(section, tables=[], notes=notes)
    return section, _dated("Suggestions", "actions", chosen), MOST_ROWS


# --- What the model is told about them ----------------------------------------

_KNOWN: dict[str, tuple[type[_Nothing], Callable[..., Found], str]] = {
    "sales_figures": (
        _Only,
        _sales_figures,
        "Totals for a period: revenue, gross profit, gross margin, orders and average order "
        "value, each compared with the period before and a year earlier. Use this for how much was "
        "sold or earned, and with a limit for one product, category, region, channel, campaign, "
        "salesperson, payment method or customer type.",
    ),
    "sales_over_time": (
        _Only,
        _sales_over_time,
        "Revenue and orders for each day, week or month of a period. The length of the period "
        "decides which. Use this for trends, best and worst months, and seasons.",
    ),
    "sales_by": (
        _By,
        _sales_by,
        "Revenue, change, share, orders, quantity, gross profit and gross margin for each product, "
        "category, region, sales channel, campaign, salesperson, payment method or customer type. "
        "Use this to rank, to compare, or to find the name of something. Use sort lowest_margin "
        "for what earns least on each sale.",
    ),
    "customers": (
        _Dates,
        _customers,
        "How many customers bought, how many were new or came back, the groups of customers with "
        "their revenue, and how many have been away for longer than usual. Single customers are "
        "not available here. They are on the Customers screen.",
    ),
    "subscriptions": (
        _Nothing,
        _subscriptions,
        "Subscribers, churn by month, and how well the estimate of who may cancel did in a test. "
        "Has no dates to choose.",
    ),
    "reviews": (
        _Search,
        _reviews,
        "How many reviews are happy, mixed or unhappy, the words that stand out in them, and the "
        "reviews of each product. Has no dates to choose. Use search for one product.",
    ),
    "bought_together": (
        _DatedSearch,
        _bought_together,
        "Pairs of products that are in the same order more often than by chance. Use search for "
        "what goes with one product.",
    ),
    "forecast": (
        _Nothing,
        _forecast,
        "Expected revenue for the coming weeks with its likely range, and how far off the method "
        "was on earlier weeks. This is the only source for anything in the future.",
    ),
    "marketing": (
        _Dates,
        _marketing,
        "Spend, clicks, attributed revenue and return on ad spend, in total and for each marketing "
        "channel.",
    ),
    "suggestions": (
        _Dates,
        _suggestions,
        "What the app's own rules say is worth doing, with the figures behind each. Use this for "
        "open questions such as what to do next or what needs attention.",
    ),
}

TOOLS: list[dict[str, Any]] = [
    {"name": name, "description": about, "input_schema": asks.model_json_schema()}
    for name, (asks, _, about) in _KNOWN.items()
]


def look_up(name: str, values: Any, context: OrgContext, facts: Facts) -> str:
    """The result as text for the model. Raises NotPossible with the reason."""
    if name not in _KNOWN:
        raise NotPossible(f"There is no such look-up. There are: {', '.join(_KNOWN)}.")
    asks, run, _ = _KNOWN[name]
    try:
        asked = asks.model_validate(values)
        section, source, rows = run(context, asked, sections.Words(context.organisation.currency))
    except ValidationError as problem:
        wrong = (
            f"{'.'.join(map(str, item['loc'])) or 'input'}: {item['msg']}"
            for item in problem.errors()
        )
        raise NotPossible("; ".join(wrong)) from None
    except HTTPException as problem:
        raise NotPossible(str(problem.detail)) from None
    return facts.add(section, source, rows)
