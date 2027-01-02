"""The check that every answer passes before somebody sees it.

It refuses an answer with a number that no look-up returned. What passes is
taken apart, so that the screen can show where each figure comes from.
"""

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel

from app.assistant.facts import Fact, Facts, LookUp, Screen
from app.assistant.number_words import numbers_in
from app.metrics.figure import PeriodOut, Provenance
from app.metrics.sales import Dimension

_REFERENCE = re.compile(r"\{(f\d+)\}")
_LINK = re.compile(r"://|\bwww\.|\]\(", re.IGNORECASE)
_LIST = re.compile(r"^[-*•]\s+")
_HEADING = re.compile(r"#+\s+(.+)|\*\*([^*]+)\*\*:?")
# What would change a value if it stood right next to it.
_JOINED_BEFORE = re.compile(r"[^\W_]$|[-−–~<>≈=+±]$|\d[.,]$")
_JOINED_AFTER = re.compile(r"^[^\W_]|^[.,]\d")
# The same with a space between: “₹700.00 cr” or “14 times as many”.
_SIGN_BEFORE = re.compile(r"\bnegative\s+$", re.IGNORECASE)
_SCALE_AFTER = re.compile(
    r"""^\s+(?: (?:k|m|mn|mln|b|bn|tn|cr|crs|l|lac|x|pc|pct)\b
    | times\s+(?:as|the|more|less|fewer|higher|lower|greater|larger|bigger|smaller|better)\b )""",
    re.VERBOSE | re.IGNORECASE,
)

# What a change says already: “9.1% more than a year earlier”.
_CHANGE = re.compile(r" (?P<way>more|higher|less|lower)(?: than (?P<then>.+))?$")
_UP = r"more|higher|greater|larger|growth|increase"
_DOWN = r"less|lower|fewer|smaller|decline|decrease"
_SAME_DAYS = r"""(?:in\s+|during\s+)?(?:(?:an?|the)\s+)?(?:same\s+)?
    (?: (?:previous|prior|earlier|preceding|last)\s+(?:period|year)
    | year\s+(?:earlier|before|ago)(?:\s+period)?
    | (?:period|year)\s+before )"""
_AGAIN = re.compile(
    rf"^\s+(?:(?P<way>{_UP}|{_DOWN})\s+)?(?:than|compared\s+(?:to|with)|versus|over|from)\s+"
    rf"(?P<then>{_SAME_DAYS})(?!\w)",
    re.VERBOSE | re.IGNORECASE,
)
_WAY_AFTER = re.compile(rf"^\s+(?P<way>{_UP}|{_DOWN})(?!\w)", re.IGNORECASE)
_WAY_BEFORE = re.compile(
    r"""\b(?:(?P<up>up|(?:grew|grown|rose|risen|climbed|increased)(?:\s+by)?
        |(?:increase|growth|rise|gain)\s+of)
    | (?P<down>down|(?:fell|fallen|dropped|declined|decreased|shrank)(?:\s+by)?
        |(?:decrease|decline|drop|fall|loss)\s+of))\s+$""",
    re.VERBOSE | re.IGNORECASE,
)
_ENDS = re.compile(r"^\s*(?:$|[.,;:)]|(?:and|but|while|which)\b)", re.IGNORECASE)
# A sentence of the app can stand there without quotation marks.
_ON_ITS_OWN = re.compile(r"(?:^|[.:!?“\"(])\s*$")


class Part(BaseModel):
    text: str
    figure: int | None = None
    """The place in `figures`. None for words."""


Kind = Literal["text", "item", "heading"]


class Paragraph(BaseModel):
    kind: Kind
    parts: list[Part]


class Shown(BaseModel):
    text: str
    label: str
    provenance: Provenance


class Limit(BaseModel):
    kind: Dimension
    name: str
    key: str
    """Empty for what is not recorded, as in the address of a screen."""


class Source(BaseModel):
    """One look-up, and the screen that shows the same."""

    title: str
    screen: Screen
    period: PeriodOut | None
    only: list[Limit]


class Reply(BaseModel):
    paragraphs: list[Paragraph]
    figures: list[Shown]
    sources: list[Source]
    left_out: int = 0
    """How many lines are missing, because they did not pass."""


class Refused(Exception):
    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def source_of(item: LookUp) -> Source:
    searched = f", names with “{item.search}”" if item.search else ""
    return Source(
        title=item.title + searched,
        screen=item.screen,
        period=item.period,
        only=[Limit(kind=kind, name=name, key=key) for kind, (name, key) in item.only.items()],
    )


def sources_of(items: list[LookUp]) -> list[Source]:
    """Each one once, in the order of their first use."""
    out: list[Source] = []
    for item in map(source_of, items):
        if item not in out:
            out.append(item)
    return out


def check(text: str, facts: Facts) -> Reply:
    lines = _lines(text)
    if not lines:
        raise Refused(["The answer is empty."])
    pieces = [(kind, _REFERENCE.split(line)) for kind, line in lines]
    own = [words for _, parts in pieces for words in parts[::2]]
    cited = [name for _, parts in pieces for name in parts[1::2]]
    # Before anything is normalised, because Ⅳ would become the letters IV.
    typed = "\n".join(_REFERENCE.split(text)[::2])
    problems = [*_wording(own, typed), *_references(cited, own, facts)]
    for _, parts in pieces:
        for place in range(1, len(parts), 2):
            before, after = parts[place - 1], parts[place + 1]
            if (
                _JOINED_BEFORE.search(before)
                or _JOINED_AFTER.search(after)
                or _SIGN_BEFORE.search(before)
                or _SCALE_AFTER.search(after)
                or (place > 1 and not before)
            ):
                problems.append(
                    f"Something is joined to {{{parts[place]}}}. A reference stands alone. It "
                    "already has its sign and unit."
                )
    if not problems:
        problems += _names(pieces, facts)
        pieces = [(kind, _once(parts, facts, problems)) for kind, parts in pieces]
    if problems:
        raise Refused(list(dict.fromkeys(problems)))
    return _answer(pieces, [facts.known[name] for name in cited])


def _once(parts: list[str], facts: Facts, problems: list[str]) -> list[str]:
    """Without the words around a value that it says itself. Smaller models write
    them often: “9.1% more than a year earlier higher than the year before”. If
    they say something else than the value, that is a problem."""
    out = list(parts)
    for place in range(1, len(out), 2):
        fact = facts.known[out[place]]
        before, after = out[place - 1], out[place + 1]
        if fact.sentence:
            after = after.removeprefix(".") if fact.text.endswith((".", "!", "?")) else after
            quoted = _ON_ITS_OWN.search(before) is None
            out[place - 1] = f"{before}“" if quoted else before
            out[place + 1] = f"”{after}" if quoted else after
        if fact.label is None or not (change := _CHANGE.search(fact.text)):
            continue
        up, then = change["way"] in ("more", "higher"), change["then"]
        again = _AGAIN.search(after) if then else None
        way = again or _WAY_AFTER.search(after)
        ways = [re.fullmatch(_UP, way["way"], re.IGNORECASE) is not None] if _way(way) else []
        ahead = _WAY_BEFORE.search(before)
        ways += [ahead["up"] is not None] if ahead else []
        other_days = again and then == "in the period before" and "year" in again["then"].lower()
        if other_days or any(each != up for each in ways):
            problems.append(
                f"{{{parts[place]}}} already says “{fact.text}”. What you wrote around it says "
                "something else."
            )
            continue
        if again:
            after = after[again.end() :]
        elif way and (not then or _ENDS.search(after[way.end() :])):
            after = after[way.end() :]
        out[place + 1] = after
        if ahead and ahead[0].split()[0].lower() in ("up", "down"):
            out[place - 1] = before[: ahead.start()]
    return out


def _way(found: re.Match[str] | None) -> bool:
    return found is not None and found["way"] is not None


def check_partly(text: str, facts: Facts) -> Reply | None:
    """The lines that pass, if they are most of the text. Each is read together
    with the ones before it, which can have the name that belongs to a figure."""
    lines = [line for line in text.splitlines() if line.strip()]
    kept: list[str] = []
    for line in lines:
        try:
            check("\n".join([*kept, line]), facts)
        except Refused:
            continue
        kept.append(line)
    if len(kept) * 2 <= len(lines):
        return None
    found = check("\n".join(kept), facts)
    # A heading without anything below it.
    shown = [
        item
        for item, after in zip(found.paragraphs, [*found.paragraphs[1:], None], strict=True)
        if item.kind != "heading" or (after and after.kind != "heading")
    ]
    return found.model_copy(update={"paragraphs": shown, "left_out": len(lines) - len(kept)})


def _lines(text: str) -> list[tuple[Kind, str]]:
    # Compatibility forms such as ½ and full-width digits become plain ones, and
    # invisible letters go, so that neither can hide a number.
    text = "".join(
        letter
        for letter in unicodedata.normalize("NFKC", text)
        if letter == "\n" or unicodedata.category(letter)[0] != "C"
    )
    out: list[tuple[Kind, str]] = []
    for line in text.replace("`", "").splitlines():
        title = _HEADING.fullmatch(line.strip())
        line = (title[1] or title[2] if title else line).replace("**", "").strip()
        words = _LIST.sub("", line)
        if words:
            kind: Kind = "heading" if title else "text" if words == line else "item"
            out.append((kind, words))
    return out


def _wording(own: list[str], typed: str) -> list[str]:
    problems = []
    text = "\n".join(own)
    if found := numbers_in(text) + numbers_in(typed):
        problems.append(
            f"These are numbers that you wrote yourself: {', '.join(dict.fromkeys(found))}. Use "
            "the reference of a value, or leave it out."
        )
    if any(letter == "%" or unicodedata.category(letter) == "Sc" for letter in text):
        problems.append("There is a percent or currency sign. References already have theirs.")
    if _LINK.search(text):
        problems.append("There is a link. The screen adds the links.")
    if any(line.startswith("|") for line in own):
        problems.append("There is a table. Write sentences or a list with “- ”.")
    if any(letter.isalpha() and "LATIN" not in unicodedata.name(letter, "") for letter in text):
        problems.append("Answer in English. Write names by their reference.")
    return problems


def _references(cited: list[str], own: list[str], facts: Facts) -> list[str]:
    unknown = [f"{{{name}}}" for name in cited if name not in facts.known]
    unknown += re.findall(r"[{}]\S*", " ".join(own))
    if not unknown:
        return []
    return [f"There is no such reference: {', '.join(dict.fromkeys(unknown))}."]


def _names(pieces: list[tuple[str, list[str]]], facts: Facts) -> list[str]:
    """A right figure under a wrong name is a wrong answer."""
    whole = "\n".join(
        "".join(facts.known[part].text if place % 2 else part for place, part in enumerate(parts))
        for _, parts in pieces
    ).casefold()
    problems = []
    for name in dict.fromkeys(name for _, parts in pieces for name in parts[1::2]):
        for group in facts.known[name].about:
            if not any(_says(whole, item.casefold()) for item in group):
                problems.append(_missing(name, facts.known[name], group, facts))
    return problems


def _says(text: str, name: str) -> bool:
    """As words of their own: “unhappy” does not say “happy”."""
    return re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text) is not None


def _missing(name: str, fact: Fact, group: tuple[str, ...], facts: Facts) -> str:
    ways = [
        next((f"{{{key}}}" for key, item in facts.known.items() if item.text == word), f"“{word}”")
        for word in group
    ]
    return (
        f"{{{name}}} is “{fact.label}”, and the answer does not say so. Name "
        f"{' or '.join(ways)} with it, or use the right figure."
    )


def _answer(pieces: list[tuple[str, list[str]]], cited: list[Fact]) -> Reply:
    figures: list[Fact] = []
    paragraphs = []
    left = iter(cited)
    for kind, parts in pieces:
        out = []
        for place, words in enumerate(parts):
            if place % 2 == 0:
                if words or len(parts) == 1:
                    out.append(Part(text=words))
                continue
            fact = next(left)
            if fact.label is None:
                out.append(Part(text=fact.text))
                continue
            if fact not in figures:
                figures.append(fact)
            out.append(Part(text=fact.text, figure=figures.index(fact)))
        paragraphs.append(Paragraph(kind=kind, parts=out))
    return Reply(
        paragraphs=paragraphs,
        figures=[
            Shown(text=item.text, label=item.label or "", provenance=item.provenance)
            for item in figures
        ],
        sources=sources_of([fact.source for fact in cited]),
    )
