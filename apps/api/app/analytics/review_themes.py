"""What customers write about in reviews.

A rating says whether a review is happy, mixed or unhappy. Only a review
without one is judged by its words, which is an estimate and works for English
only. How good that estimate is, is measured on the reviews that have both.

Review text comes from outside the company. It is counted and quoted, never
followed as an instruction and never sent anywhere.
"""

import uuid
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from app.analytics.language import is_english, terms
from app.analytics.minimums import MINIMUMS
from app.core.models import Organisation, Review
from app.core.numbers import plain, ratio

Mood = Literal["happy", "mixed", "unhappy"]

THEMES = 8
QUOTES = 3
QUOTE_LENGTH = 280
MAX_PRODUCTS = 200
MIN_REVIEWS_FOR_THEME = 3
MIN_SHARE_FOR_THEME = Decimal("0.03")
# From the makers of the word list: beyond this, a text leans to one side.
LEANS = 0.05

# A file with fewer ratings than this, none above 5, may still be out of 10.
CLEAR_RATINGS = 20
MIN_SHARE_ABOVE_5 = 0.05

LETTERS: dict[Mood | None, str] = {"happy": "h", "mixed": "m", "unhappy": "u", None: "-"}
"""One letter for each review, so that the moods of many reviews stay small."""

Row = tuple[str, str, Decimal | None, date | None, uuid.UUID]
"""Product, text, rating, day and the import it came from."""


@dataclass(frozen=True)
class Read:
    product: str
    text: str
    rating: Decimal | None
    scale: int | None
    day: date | None
    mood: Mood | None
    """None when there is no rating and no English word that shows an opinion."""


def scales_of(rows: list[Row]) -> dict[uuid.UUID, int | None]:
    """Whether the ratings of each import run to 5 or to 10. None when that is
    not clear, because a 4 is a good rating on one and a bad one on the other."""
    ratings: dict[uuid.UUID, list[Decimal]] = defaultdict(list)
    for _, _, rating, _, upload in rows:
        if rating is not None:
            ratings[upload].append(rating)
    some_out_of_10 = any(max(found) > 5 for found in ratings.values())
    scales: dict[uuid.UUID, int | None] = {}
    for upload, found in ratings.items():
        above_5 = sum(rating > 5 for rating in found)
        if not above_5:
            clear = len(found) >= CLEAR_RATINGS or not some_out_of_10
            scales[upload] = 5 if clear else None
        else:
            clear = max(found) <= 10 and above_5 >= MIN_SHARE_ABOVE_5 * len(found)
            scales[upload] = 10 if clear else None
    return scales


def mood_of_rating(rating: Decimal, scale: int) -> Mood:
    share = rating / scale
    if share >= Decimal("0.7"):
        return "happy"
    return "mixed" if share > Decimal("0.4") else "unhappy"


def mood_of_text(analyzer: SentimentIntensityAnalyzer, text: str) -> Mood | None:
    scores = analyzer.polarity_scores(text)
    if not scores["pos"] and not scores["neg"]:
        return None
    if scores["compound"] >= LEANS:
        return "happy"
    return "unhappy" if scores["compound"] <= -LEANS else "mixed"


def _themes(reviews: list[Read], mood: Mood) -> list[dict[str, Any]]:
    """Terms that are more common in these reviews than in the others."""
    inside = [item for item in reviews if item.mood == mood]
    outside = [item for item in reviews if item.mood not in (mood, None)]
    if not inside:
        return []
    using: dict[str, list[Read]] = defaultdict(list)
    for item in inside:
        for term in terms(item.text):
            using[term].append(item)
    elsewhere = Counter(term for item in outside for term in terms(item.text) if term in using)
    least = max(MIN_REVIEWS_FOR_THEME, MIN_SHARE_FOR_THEME * len(inside))

    def lead(term: str) -> Decimal:
        there = ratio(elsewhere[term], len(outside)) if outside else Decimal(0)
        return ratio(len(using[term]), len(inside)) - there

    ranked = sorted(
        (term for term, found in using.items() if len(found) >= least and lead(term) > 0),
        key=lambda term: (-lead(term), -len(term), term),
    )
    chosen: list[str] = []
    seen: list[set[int]] = []
    for term in ranked:
        # Words that nearly always come together are one theme, not two.
        where = {id(item) for item in using[term]}
        if any(len(where & other) >= 0.8 * min(len(where), len(other)) for other in seen):
            continue
        chosen.append(term)
        seen.append(where)
        if len(chosen) == THEMES:
            break
    return [
        {
            "term": term,
            "reviews": len(using[term]),
            "share": plain(ratio(len(using[term]), len(inside))),
            "quotes": [
                {
                    "product": item.product,
                    "text": item.text[:QUOTE_LENGTH],
                    "cut": len(item.text) > QUOTE_LENGTH,
                    "rating": plain(item.rating) if item.rating is not None else None,
                    "scale": item.scale,
                    "day": item.day.isoformat() if item.day else None,
                }
                for item in _newest(using[term])
            ],
        }
        for term in chosen
    ]


def _newest(reviews: list[Read]) -> list[Read]:
    """Different texts only, so three copies of one sentence are shown once."""
    different: dict[str, Read] = {}
    for item in sorted(reviews, key=lambda item: item.day or date.min, reverse=True):
        different.setdefault(item.text, item)
    return list(different.values())[:QUOTES]


def _products(reviews: list[Read], scale: int | None) -> list[dict[str, Any]]:
    by_product: dict[str, list[Read]] = defaultdict(list)
    for item in reviews:
        by_product[item.product].append(item)
    rows = []
    for product, found in by_product.items():
        ratings = [
            item.rating * scale / item.scale
            for item in found
            if item.rating is not None and item.scale and scale
        ]
        judged = [item for item in found if item.mood]
        unhappy = sum(item.mood == "unhappy" for item in judged)
        rows.append(
            {
                "product": product,
                "reviews": len(found),
                "average_rating": (
                    plain((sum(ratings) / len(ratings)).quantize(Decimal("0.01")))
                    if ratings
                    else None
                ),
                "judged": len(judged),
                "unhappy": unhappy,
                "unhappy_share": plain(ratio(unhappy, len(judged))) if judged else None,
            }
        )
    rows.sort(key=lambda row: (-row["unhappy"], -row["reviews"], row["product"]))
    return rows


def _months(reviews: list[Read]) -> list[dict[str, Any]]:
    """Every month from the first review to the last, also those without one."""
    counts = Counter((item.day.replace(day=1), item.mood) for item in reviews if item.day)
    if not counts:
        return []
    month, last = min(month for month, _ in counts), max(month for month, _ in counts)
    months = []
    while month <= last:
        months.append(
            {
                "month": month.isoformat(),
                **{mood or "not_judged": counts[month, mood] for mood in LETTERS},
            }
        )
        month = (month + timedelta(days=32)).replace(day=1)
    return months


def analyse(session: Session, organisation: Organisation) -> dict[str, Any]:
    rows = session.execute(
        select(Review.product_ref, Review.body, Review.rating, Review.review_date, Review.upload_id)
        .where(Review.organisation_id == organisation.id, Review.is_current)
        .order_by(Review.id)
    ).all()
    wanted = MINIMUMS.review_themes_reviews
    if len(rows) < wanted:
        return {
            "reason": f"Themes need {wanted} reviews. Your data has {len(rows)}.",
            "reviews": len(rows),
        }
    return summarise([tuple(row) for row in rows])


def summarise(rows: list[Row]) -> dict[str, Any]:
    analyzer = SentimentIntensityAnalyzer()
    scales = scales_of(rows)
    # Averages need one scale. Everything is put on 5 when files differ.
    used = {scale for scale in scales.values() if scale}
    common = used.pop() if len(used) == 1 else 5 if used else None
    english = [is_english(row[1]) for row in rows]
    # A text without small words, like "Great mug", is read like the others.
    mostly_english = english.count(True) >= english.count(False)
    reviews: list[Read] = []
    rated = unclear = compared = agreed = 0
    for (product, text, rating, day, upload), reads_english in zip(rows, english, strict=True):
        judge = mostly_english if reads_english is None else reads_english
        estimate = mood_of_text(analyzer, text) if judge else None
        mood = estimate
        scale = scales[upload] if rating is not None else None
        if rating is not None and scale:
            rated += 1
            mood = mood_of_rating(rating, scale)
            if estimate:
                compared += 1
                agreed += estimate == mood
        elif rating is not None:
            unclear += 1
            rating = None
        reviews.append(Read(product, text, rating, scale, day, mood))
    moods = Counter(item.mood for item in reviews)
    days = [item.day for item in reviews if item.day]
    products = _products(reviews, common)
    return {
        "reason": None,
        "reviews": len(reviews),
        "first_day": min(days).isoformat() if days else None,
        "last_day": max(days).isoformat() if days else None,
        "rating_scale": common,
        "rated": rated,
        "unclear_ratings": unclear,
        "estimated": sum(item.mood is not None for item in reviews) - rated,
        "not_judged": moods[None],
        "happy": moods["happy"],
        "mixed": moods["mixed"],
        "unhappy": moods["unhappy"],
        "compared": compared,
        "agreed": agreed,
        "unhappy_themes": _themes(reviews, "unhappy"),
        "happy_themes": _themes(reviews, "happy"),
        "reviewed_products": len(products),
        "products": products[:MAX_PRODUCTS],
        "months": _months(reviews),
        # In the order of the rows. A capital when the rating decided.
        "moods": "".join(
            LETTERS[item.mood].upper() if item.scale else LETTERS[item.mood] for item in reviews
        ),
        "scales": {str(upload): scale for upload, scale in scales.items() if scale},
    }
