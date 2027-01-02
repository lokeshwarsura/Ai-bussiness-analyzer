"""Finds numbers in a text, also when they are written as words."""

import re
import unicodedata

_WORDS = re.compile(
    r"""\b(?:
      zero | two | three | four | five | six | seven | eight | nine | ten | eleven | twelve
    | (?:thir|four|fif|six|seven|eigh|nine)teen(?:ths?)?
    | (?:twen|thir|for|fif|six|seven|eigh|nine)(?:ty|tieths?)
    | (?:hundred|thousand|million|billion)ths?
    | tens | hundreds? | thousands? | millions? | billions? | trillions?
    | lakhs? | lacs? | crores? | dozens?
    | second | thirds? | (?:four|fif|six|seven|eigh|nin|ten|eleven|twelf)ths?
    | half | halves | halved? | halving | quarters?\s+(?:of|more|less|higher|lower)
    | (?:by|up|down|nearly|almost|roughly|about|around)\s+a\s+quarter
    | doubled? | doubles | doubling | tripled? | triples | tripling | quadrupled? | trebled?
    | twice | thrice | \w*(?:two|three|four|five|six|seven|eight|nine|ten|hundred|thousand)-?fold
    | couple\s+of | percent | per\s+cent | minus
    )\b""",
    re.VERBOSE | re.IGNORECASE,
)
# "One customer" is a number. "This one" and "one of them" are not.
_ONE = re.compile(
    r"\b(?:(?P<before>\w+)\s+)?one\b(?!\s+(?:of|or|another|way|by|that|which)\b)", re.IGNORECASE
)
_NOT_A_NUMBER = {
    *("this", "that", "the", "which", "each", "every", "another", "other", "no", "any", "some"),
    *("last", "next", "previous"),
}


def numbers_in(text: str) -> list[str]:
    """The numbers as they are written, for a message."""
    found = re.findall(r"\S+", text)
    digits = [
        word for word in found if any(unicodedata.category(letter)[0] == "N" for letter in word)
    ]
    words = [match[0] for match in _WORDS.finditer(text)]
    ones = [
        match[0]
        for match in _ONE.finditer(text)
        if (match["before"] or "").lower() not in _NOT_A_NUMBER
    ]
    return digits + words + ones
