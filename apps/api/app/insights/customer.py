"""What to do about one customer, and why.

Written rules over calculated facts, first match wins. Each suggestion carries
the facts that led to it and promises no effect. No match, no suggestion.
"""

from datetime import date

from pydantic import BaseModel

from app.metrics.customers import Lapsing, Scores


class Suggestion(BaseModel):
    title: str
    because: list[str]


def days(number: int) -> str:
    return "1 day" if number == 1 else f"{number:,} days"


def usual_gap(row: Lapsing) -> str:
    if row.basis == "own":
        return f"Their longest gap between purchases was {days(row.usual_gap)}."
    whose = f"{row.group} customers" if row.basis == "segment" else "your customers"
    return f"9 in 10 repeat purchases of {whose} come within {days(row.usual_gap)}."


def why_quiet(row: Lapsing) -> str:
    return f"No purchase for {days(row.quiet_days)}. {usual_gap(row)}"


def suggest(
    scores: Scores | None,
    gap: Lapsing | None,
    risk_reasons: list[str] | None,
    subscribed: bool,
    until: date,
    first_purchase: date | None,
) -> Suggestion | None:
    if risk_reasons is not None:
        return Suggestion(
            title="Talk to them before they cancel",
            because=["Among the tenth of subscribers most likely to cancel.", *risk_reasons],
        )
    if gap and not subscribed and gap.quiet_days > gap.usual_gap:
        if scores and scores.value == 3:
            return Suggestion(
                title="Contact them personally",
                because=[why_quiet(gap), "They are in your top third of customers by revenue."],
            )
        return Suggestion(title="Send them a reminder", because=[why_quiet(gap)])
    if scores is None:
        return None
    if scores.segment == "new" and gap and gap.purchases == 1 and first_purchase:
        since = (until - first_purchase).days
        when = f"{days(since)} before your latest order" if since else "on your latest order day"
        return Suggestion(
            title="Invite them to buy again",
            because=[f"Their first purchase was {when}.", usual_gap(gap)],
        )
    if scores.segment == "best":
        return Suggestion(
            title="Thank them, and ask for a review",
            because=["They are in your top third for how recently, how often and how much."],
        )
    return None
