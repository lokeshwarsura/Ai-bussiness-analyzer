"""Pairs, churn risk, review themes and the forecast over HTTP. No calculation happens here."""

import uuid
from datetime import UTC, date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import func, literal, select

from app.analytics import runs
from app.analytics.levels import LEVELS, Level, level_of
from app.analytics.minimums import MINIMUMS
from app.analytics.runs import Kind, State
from app.core.models import AnalysisRun, Product, Review
from app.core.numbers import ExactDecimal, ratio
from app.metrics import pairs as pair_metrics
from app.metrics.figure import Analysis, Exclusion, PeriodOut, Provenance, SourceUpload
from app.metrics.period import Period
from app.metrics.remembered import remembered
from app.metrics.routes import InDates, period_out
from app.metrics.sales import (
    UPLOAD_PRODUCTS,
    WITHOUT_PRODUCTS,
    SalesFilter,
    contains,
    data_range,
    line_sources,
    lines_left_out,
    source_uploads,
)
from app.organisations.context import Analyst, OrgContext, Viewer

router = APIRouter(prefix="/organisations/{organisation_id}/analyses", tags=["analyses"])


class PairOut(BaseModel):
    first: str
    first_name: str | None
    second: str
    second_name: str | None
    together: int
    by_chance: ExactDecimal
    share_of_first: ExactDecimal
    share_of_second: ExactDecimal


class Pairs(Analysis):
    total: int = 0
    pairs: list[PairOut] = Field(default_factory=list)


class RiskTest(BaseModel):
    """How the prediction did on a later period that it had not seen."""

    start: date
    end: date
    subscribers: int
    cancelled: int
    picked: int
    found: int
    found_at_random: ExactDecimal
    better_than_random: bool


class RiskLevel(BaseModel):
    """How many subscribers have such a chance now, and what became of those who
    had it in the test."""

    level: Level
    at_least: ExactDecimal
    subscribers: int
    tested: int
    cancelled: int


class RiskBar(BaseModel):
    start: ExactDecimal
    end: ExactDecimal
    subscribers: int


class RiskCustomer(BaseModel):
    customer_id: str
    chance: ExactDecimal
    plan: str | None
    since: date
    reasons: list[str]


class ChurnRisk(Analysis):
    state: State
    as_of: date | None = None
    horizon_days: int | None = None
    test: RiskTest | None = None
    already_ending: int = 0
    predicted: int = 0
    """Subscribers with a chance. Those with an end date already have none."""
    levels: list[RiskLevel] = Field(default_factory=list)
    spread: list[RiskBar] = Field(default_factory=list)
    total: int = 0
    customers: list[RiskCustomer] = Field(default_factory=list)


class Quote(BaseModel):
    product: str
    text: str
    cut: bool
    rating: ExactDecimal | None
    scale: int | None
    day: date | None


class Theme(BaseModel):
    term: str
    reviews: int
    share: ExactDecimal
    quotes: list[Quote]


class ReviewedProduct(BaseModel):
    product: str
    name: str | None
    reviews: int
    average_rating: ExactDecimal | None
    judged: int
    """Reviews of which it is known whether they are happy."""
    unhappy: int
    unhappy_share: ExactDecimal | None


class ReviewMonth(BaseModel):
    month: date
    happy: int
    mixed: int
    unhappy: int
    not_judged: int


class ReviewOut(BaseModel):
    product: str
    name: str | None
    text: str
    cut: bool
    rating: ExactDecimal | None
    scale: int | None
    """What the rating is out of. None when that is not clear."""
    day: date | None
    mood: Literal["happy", "mixed", "unhappy"] | None
    from_words: bool
    """An estimate from the words, because there is no rating that can be used."""


class Reviews(BaseModel):
    state: State
    total: int = 0
    reviews: list[ReviewOut] = Field(default_factory=list)


class ReviewThemes(Analysis):
    state: State
    reviews: int = 0
    rating_scale: int | None = None
    rated: int = 0
    estimated: int = 0
    not_judged: int = 0
    unclear_ratings: int = 0
    """Ratings that were not used, because their scale is not known."""
    happy: int = 0
    mixed: int = 0
    unhappy: int = 0
    happy_share: ExactDecimal | None = None
    mixed_share: ExactDecimal | None = None
    unhappy_share: ExactDecimal | None = None
    """Of the reviews that could be judged."""
    compared: int = 0
    """Reviews with both a rating and an estimate from their words."""
    agreed: int = 0
    unhappy_themes: list[Theme] = Field(default_factory=list)
    happy_themes: list[Theme] = Field(default_factory=list)
    reviewed_products: int = 0
    products: list[ReviewedProduct] = Field(default_factory=list)
    """Those with the most unhappy reviews, when there are very many."""
    months: list[ReviewMonth] = Field(default_factory=list)


class SoldWeek(BaseModel):
    start: date
    end: date
    revenue: ExactDecimal


class Expected(BaseModel):
    """What to expect, and the range that held 8 in 10 of the earlier forecasts."""

    expected: ExactDecimal
    low: ExactDecimal
    high: ExactDecimal


class ExpectedWeek(Expected):
    start: date
    end: date


class SalesGap(BaseModel):
    """Weeks without any order. Only the weeks after them are used."""

    start: date
    end: date
    weeks_before: int


class ForecastRound(BaseModel):
    start: date
    end: date
    expected: ExactDecimal
    actual: ExactDecimal
    difference: ExactDecimal | None
    """How far off it was, as a share of what was sold. Below zero is too low."""


class ForecastMethod(BaseModel):
    key: str
    name: str
    how: str
    simple: bool
    expects: ExactDecimal | None
    """Its total for the coming weeks. None when it cannot be used on the latest."""
    error: ExactDecimal
    closer: int
    """Rounds in which it was closer than the best simple rule."""


class ForecastTest(BaseModel):
    """How the methods did on earlier weeks that they had not seen. An error is
    what the forecasts were off by, as a share of what was sold."""

    error: ExactDecimal
    simple: str
    simple_error: ExactDecimal
    too_low: int
    too_high: int
    inside: int
    weeks: int
    rounds: list[ForecastRound]
    methods: list[ForecastMethod]


class Forecast(Analysis):
    state: State
    currency: str
    history: list[SoldWeek] = Field(default_factory=list)
    weeks: list[ExpectedWeek] = Field(default_factory=list)
    total: Expected | None = None
    method: str | None = None
    better: bool = False
    """Whether the method was better than every simple rule."""
    gap: SalesGap | None = None
    partial_weeks: int = 0
    test: ForecastTest | None = None


class Started(BaseModel):
    state: State


@remembered(router, "/pairs")
def read_pairs(
    chosen: InDates,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Pairs:
    db, organisation = chosen.context.db, chosen.context.organisation
    provenance = Provenance(
        definition=pair_metrics.DEFINITION,
        period=period_out(chosen.period),
        records_used=0,
        record_name="orders",
        excluded=[],
        uploads=[],
        calculated_at=datetime.now(UTC),
    )
    if chosen.period is None:
        return Pairs(
            reason="Upload your sales to see this.", needs_upload="sales", provenance=provenance
        )
    found = pair_metrics.pairs(db, organisation, chosen.period, limit, offset)
    provenance.uploads, provenance.excluded = line_sources(
        db, organisation, chosen.period, SalesFilter(with_products=True)
    )
    provenance.records_used = found.orders
    if found.too_large:
        provenance.excluded.append(
            Exclusion(
                reason=f"Orders with more than {pair_metrics.MAX_PRODUCTS} different products",
                count=found.too_large,
            )
        )
    reason = needs = None
    whole = any(item.reason == WITHOUT_PRODUCTS for item in provenance.excluded)
    if not found.orders and whole:
        reason, needs = UPLOAD_PRODUCTS, "sales"
    elif found.several_products < MINIMUMS.pairs_multi_item_orders:
        reason = (
            f"This needs {MINIMUMS.pairs_multi_item_orders} orders with two or more products. "
            f"This period has {found.several_products}."
        )
    elif not found.total:
        reason = "No two products are bought together more often than by chance."
    return Pairs(
        reason=reason,
        needs_upload=needs,
        provenance=provenance,
        total=found.total,
        pairs=[PairOut.model_validate(item, from_attributes=True) for item in found.pairs],
    )


_CHURN_RISK = (
    "A prediction of who will have no subscription {days} days after the last day in your "
    "subscription data. It learned from earlier days whose outcome is known, and was tested on "
    "the latest one. Shown is the tenth of subscribers with the highest chance."
)
_THEMES = (
    "Words and pairs of words that are more common in unhappy reviews than in the others, or in "
    "happy ones. A rating decides whether a review is happy. Without a rating it is estimated "
    "from English words that show an opinion. Texts in other languages are not judged."
)
_FORECAST = (
    "Revenue expected in each of the coming weeks, Monday to Sunday. Several methods were tested "
    "on earlier weeks, each time with only the weeks before them. A method replaces a simple rule "
    "only when it was closer in at least 9 of 10 tests and saved at least a tenth of the error. "
    "The range is as wide as 8 in 10 of the errors in those tests."
)
_STATES = {
    "not_started": "This has not been worked out for your current data yet.",
    "waiting": "This is being worked out.",
}


def _latest(
    context: OrgContext, kind: Kind, definition: str, record_name: str, nothing: str
) -> tuple[State, dict[str, Any] | None, dict[str, Any]]:
    """The state, the result if it can be shown, and what every answer has."""
    db = context.db
    state, run = runs.latest(db, context.organisation.id, kind)
    uploads, skipped = _uploads_of(context, run)
    provenance = Provenance(
        definition=definition,
        period=None,
        records_used=0,
        record_name=record_name,
        excluded=(
            [Exclusion(reason="Rows skipped when these files were imported", count=skipped)]
            if skipped
            else []
        ),
        uploads=uploads,
        calculated_at=(run and run.finished_at) or datetime.now(UTC),
    )
    result = run.result if run else None
    reason = result["reason"] if result else (run and run.failure) or _STATES.get(state, nothing)
    needs = runs.ANALYSES[kind].needs if state == "no_data" else None
    shared = {"reason": reason, "needs_upload": needs, "provenance": provenance, "state": state}
    return state, result, shared


def _uploads_of(context: OrgContext, run: AnalysisRun | None) -> tuple[list[SourceUpload], int]:
    ids = frozenset(uuid.UUID(item) for item in run.inputs[1:]) if run else frozenset()
    return source_uploads(context.db, ids)


@router.get("/churn-risk")
def read_churn_risk(
    context: Viewer,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
    level: Level | Literal["all"] | None = None,
) -> ChurnRisk:
    """Without a level, the tenth with the highest chance, which the test is about."""
    _, result, shared = _latest(
        context,
        "churn_risk",
        _CHURN_RISK.format(days=90),
        "subscribers",
        "Upload your subscriptions to see who may cancel.",
    )
    if not result or not result["test"]:
        return ChurnRisk(**shared)
    test = result["test"]
    provenance: Provenance = shared["provenance"]
    provenance.period = PeriodOut(start=test["start"], end=test["end"])
    provenance.records_used = test["subscribers"]
    if not test["better_than_random"]:
        shared["reason"] = (
            "The prediction was not clearly better than picking at random, so nobody is listed."
        )
    customers = result["customers"]
    if level:
        customers = [
            item
            for item in [*customers, *result["others"]]
            if level in ("all", level_of(item["chance"]))
        ]
    bars = len(result["spread"])
    return ChurnRisk(
        **shared,
        as_of=result["as_of"],
        horizon_days=result["horizon_days"],
        test=RiskTest(**test),
        already_ending=result["already_ending"],
        predicted=sum(result["spread"]),
        levels=[
            RiskLevel(
                level=name,
                at_least=least,
                subscribers=result["levels"][name],
                tested=test["levels"][name]["subscribers"],
                cancelled=test["levels"][name]["cancelled"],
            )
            for name, least in LEVELS.items()
        ],
        spread=[
            RiskBar(start=ratio(bar, bars), end=ratio(bar + 1, bars), subscribers=number)
            for bar, number in enumerate(result["spread"])
        ],
        total=len(customers),
        customers=customers[offset : offset + limit],
    )


@router.get("/reviews")
def read_reviews(context: Viewer) -> ReviewThemes:
    _, result, shared = _latest(
        context,
        "review_themes",
        _THEMES,
        "reviews",
        "Upload your reviews to see what customers write about.",
    )
    if not result or result["reason"]:
        return ReviewThemes(**shared, reviews=result["reviews"] if result else 0)
    provenance: Provenance = shared["provenance"]
    provenance.records_used = result["reviews"]
    if result["first_day"]:
        provenance.period = PeriodOut(start=result["first_day"], end=result["last_day"])
    if result["unclear_ratings"]:
        provenance.excluded.append(
            Exclusion(
                reason="Ratings that may be out of 5 or out of 10, or are above 10",
                count=result["unclear_ratings"],
            )
        )
    names = _product_names(context)
    judged = result["happy"] + result["mixed"] + result["unhappy"]
    shares = {
        f"{mood}_share": ratio(result[mood], judged) if judged else None
        for mood in ("happy", "mixed", "unhappy")
    }
    elsewhere = ("reason", "products", "first_day", "last_day", "moods", "scales")
    rest = {key: value for key, value in result.items() if key not in elsewhere}
    return ReviewThemes(
        **shared,
        **rest,
        **shares,
        products=[
            ReviewedProduct(**item, name=names.get(item["product"])) for item in result["products"]
        ],
    )


def _product_names(context: OrgContext) -> dict[str, str]:
    rows = context.db.execute(
        select(Product.product_ref, Product.name).where(
            Product.organisation_id == context.organisation.id, Product.is_current
        )
    )
    return dict(rows.all())


_MOODS = {"h": "happy", "m": "mixed", "u": "unhappy"}
_LONGEST_TEXT = 2000


@router.get("/reviews/list")
def read_single_reviews(
    context: Viewer,
    mood: Literal["happy", "mixed", "unhappy", "not_judged"] | None = None,
    product: Annotated[str | None, Query(max_length=200)] = None,
    search: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 10,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Reviews:
    """The reviews that were counted, the newest first, each with its mood."""
    db, organisation = context.db, context.organisation
    state, run = runs.latest(db, organisation.id, "review_themes")
    result = run.result if run else None
    if not result or result["reason"]:
        return Reviews(state=state)
    # The moods were written down in the order of the rows, one letter for each.
    # Only a run about exactly these imports gets here, so the rows are the same.
    place = func.row_number().over(order_by=Review.id).label("place")
    rows = (
        select(Review, place)
        .where(Review.organisation_id == organisation.id, Review.is_current)
        .subquery()
    )
    letters = func.unnest(func.string_to_array(literal(result["moods"]), None))
    moods = letters.table_valued(
        "letter", with_ordinality="place", joins_implicitly=True
    ).render_derived()
    found = select(rows, moods.c.letter).where(moods.c.place == rows.c.place)
    if mood:
        letter = next((key for key, name in _MOODS.items() if name == mood), "-")
        found = found.where(func.lower(moods.c.letter) == letter)
    if product is not None:
        found = found.where(rows.c.product_ref == product)
    if search:
        found = found.where(contains(search, rows.c.body))
    total = db.scalar(select(func.count()).select_from(found.subquery())) or 0
    page = db.execute(
        found.order_by(rows.c.review_date.desc().nulls_last(), rows.c.id.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    names = _product_names(context)
    return Reviews(
        state=state,
        total=total,
        reviews=[
            ReviewOut(
                product=row.product_ref,
                name=names.get(row.product_ref),
                text=row.body[:_LONGEST_TEXT],
                cut=len(row.body) > _LONGEST_TEXT,
                rating=row.rating,
                scale=result["scales"].get(str(row.upload_id)) if row.rating is not None else None,
                day=row.review_date,
                mood=_MOODS.get(row.letter.lower()),
                from_words=row.letter in _MOODS,
            )
            for row in page
        ],
    )


@router.get("/forecast")
def read_forecast(context: Viewer) -> Forecast:
    db, organisation = context.db, context.organisation
    _, result, shared = _latest(
        context,
        "forecast",
        _FORECAST,
        "full weeks of sales",
        "Upload your sales to see a forecast.",
    )
    if not result:
        return Forecast(**shared, currency=organisation.currency)
    provenance: Provenance = shared["provenance"]
    history, gap = result["history"], result["gap"]
    provenance.records_used = len(history)
    if history:
        provenance.period = PeriodOut(start=history[0]["start"], end=history[-1]["end"])
    provenance.excluded += lines_left_out(
        db, organisation, Period(date.min, date.max), SalesFilter()
    )
    if data_range(db, organisation) is None:
        shared["reason"] = f"None of your orders counts as a sale in {organisation.currency}."
    left_out = {
        "Weeks that your data covers only in part": result["partial_weeks"],
        "Weeks before a gap without orders": gap["weeks_before"] if gap else 0,
    }
    provenance.excluded += [
        Exclusion(reason=reason, count=count) for reason, count in left_out.items() if count
    ]
    rest = {key: value for key, value in result.items() if key != "reason"}
    return Forecast(**shared, **rest, currency=organisation.currency)


@router.post("/{kind}/start")
def start_analysis(kind: Kind, context: Analyst) -> Started:
    """Again after a failure, or for data from before this analysis existed."""
    state = runs.start_again(context.db, context.organisation.id, kind)
    if state == "no_data":
        raise HTTPException(409, "There is no data for this yet.")
    context.db.commit()
    return Started(state=state)
