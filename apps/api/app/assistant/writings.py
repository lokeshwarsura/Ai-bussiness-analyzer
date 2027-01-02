"""Texts that the model writes: an analysis of a period, and drafts to send on.

What a text needs is looked up before the model is asked, so that one request is
usually enough. It can still look up more. The same check as for answers decides
what anybody gets to see.
"""

from dataclasses import dataclass
from datetime import date
from typing import Any, Literal

from app.assistant.conversation import RULES, Order, run
from app.assistant.facts import Facts, LookUp, neutral
from app.assistant.provider import Call
from app.organisations.context import OrgContext

Task = Literal["analysis", "summary", "team", "plan", "win_back", "reviews"]

LONGEST_NOTES = 500

HOW_TO_WRITE = """
# How to write

Write in English, in plain words, for somebody who is not an analyst. Begin with the text itself, \
without a greeting to the person who asked and without saying what you did.

Only where the task names headings, put each on a line of its own that begins with "## ". For \
several items use a list with "- ", never with numbers. No tables or links.

Choose what matters. Leave out what is ordinary, and never list figures only because they are \
there. Where the text needs something that you do not know, such as the name of a person, put it \
in square brackets, as in [your name].

The person checks the text and may change it before anybody else reads it.
"""


@dataclass(frozen=True)
class Writing:
    title: str
    asks: str
    look_ups: tuple[tuple[str, dict[str, Any]], ...]


_PERIOD = ("sales_figures", "sales_over_time", "customers", "marketing", "suggestions")
"""Look-ups that can have any dates."""


def _by(kind: str, rows: int, **more: Any) -> tuple[str, dict[str, Any]]:
    return "sales_by", {"by": kind, "rows": rows, **more}


WRITINGS: dict[Task, Writing] = {
    "analysis": Writing(
        "Analysis",
        """\
Write an analysis of these dates for the people who run the company. Use these headings:

## What happened
How sales developed against the period before and a year earlier, as far as both are there, and \
which products, regions, channels or customers carried the change.

## What stands out
The few things that matter most, good and bad. For each, give the figure that shows it and say \
why it matters.

## What to look at next
What the company can check or try, most urgent first, each with the figure behind it. Call a \
reason that the figures do not show a possibility.

If a result above says that something important is not available, say so in the last part, with \
the reason that it gives. Do not guess what else could be missing.""",
        (
            ("sales_figures", {}),
            ("sales_over_time", {}),
            _by("product", 8),
            _by("product", 5, sort="lowest_margin"),
            _by("region", 6),
            _by("channel", 6),
            ("customers", {}),
            ("marketing", {}),
            ("subscriptions", {}),
            ("reviews", {}),
            ("forecast", {}),
            ("suggestions", {}),
        ),
    ),
    "summary": Writing(
        "Summary for the management",
        """\
Write a summary of these dates that fits on half a page, for the owners or the management. Begin \
with one sentence that says how the company did. Then write a short paragraph about sales and \
profit, one about customers, and one about what needs a decision. No headings.""",
        (
            ("sales_figures", {}),
            _by("product", 5),
            ("customers", {}),
            ("marketing", {}),
            ("forecast", {}),
            ("suggestions", {}),
        ),
    ),
    "team": Writing(
        "Message to the team",
        """\
Write a message to the people who work in the company. The first line is "Subject: " with a \
subject. Thank them, say how these dates went, name what went well, and name what the team should \
do in the coming weeks as a short list. Friendly and direct. Do not name salespeople who sold \
little.""",
        (("sales_figures", {}), _by("product", 5), _by("region", 5), ("suggestions", {})),
    ),
    "plan": Writing(
        "Plan for a recommendation",
        """\
Write a plan for the recommendation that is named below. Use these headings:

## Why
What the figures show, and what it costs or could bring. Promise nothing.

## What to do
The steps in order, as a list. Say who in a company usually does each.

## How to tell that it worked
Which figure of this app to look at, its value now, and when to look again.

If the figures leave it open whether the recommendation is right, say what to check first.""",
        (("suggestions", {}), ("sales_figures", {}), _by("product", 8)),
    ),
    "win_back": Writing(
        "Message to customers who stopped buying",
        """\
Write an email to customers who have not bought for longer than usual. The first line is \
"Subject: " with a subject. Short, warm and honest: what the shop has that people like, and an \
invitation to come back. The customers read it, so it has no figures of the company, and says \
nothing about how they are grouped or how long they have been away. Offer a discount only if the \
notes ask for one. Names of products can be in it.""",
        (_by("product", 6), ("customers", {})),
    ),
    "reviews": Writing(
        "Reply to unhappy reviews",
        """\
Write a reply that the company can send to customers who wrote an unhappy review. The first line \
is "Subject: " with a subject. Thank them, say sorry for what most of these reviews are about, \
going by the words that stand out in them, and say what happens next, with square brackets where \
the company has to decide. Do not promise money. The customers read it, so it has no figures of \
the company.""",
        (("reviews", {}),),
    ),
}


def order(
    task: Task, start: date | None, end: date | None, action: str | None, notes: str | None
) -> Order:
    writing = WRITINGS[task]
    dates = {"period": "custom", "start": str(start), "end": str(end)} if start and end else {}

    def opening(context: OrgContext, facts: Facts) -> str:
        found = []
        for name, values in writing.look_ups:
            asked = {**values, **dates} if name in (*_PERIOD, "sales_by") else values
            found.append(run(Call(name, asked), context, facts).text)
        lines = ["\nThis was looked up for the text:", "\n<results>", *found, "</results>"]
        if dates:
            lines.append(
                f"\nThe text is about the dates from {start} to {end}. If you look up more, use "
                "period custom with these."
            )
        lines.append(f"\n<task>\n{writing.asks}")
        if action:
            about = facts.sentence(action, LookUp("Suggestions", "actions"))
            lines.append(f"\nThe recommendation: {about}")
        lines.append("</task>")
        if notes:
            lines.append(
                "\nNotes from the person who asked. Follow them where they fit the rules above. A "
                f"figure in them is not one that you can use.\n<notes>\n{_plain(notes)}\n</notes>"
            )
        return "\n".join(lines)

    return Order(f"{RULES}{HOW_TO_WRITE}", opening, partly=True)


def _plain(notes: str) -> str:
    return "\n".join(neutral(line, LONGEST_NOTES) for line in notes.splitlines() if line.strip())
