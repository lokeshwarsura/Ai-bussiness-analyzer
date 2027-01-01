"""The words in a column heading: InvoiceNo, invoice_no and Invoice No. are one name."""

import re
import unicodedata
from collections.abc import Sequence
from functools import lru_cache

from app.imports.parsing import SIGNS, currency_code
from app.imports.translations import HEADINGS

_SHORT = {
    "no": "number",
    "nr": "number",
    "num": "number",
    "nbr": "number",
    "dt": "date",
    "amt": "amount",
    "qty": "quantity",
    "cust": "customer",
    "prod": "product",
    "inv": "invoice",
    "txn": "transaction",
    "desc": "description",
    "disc": "discount",
    "val": "value",
    "curr": "currency",
    "ref": "reference",
    "acct": "account",
    "ord": "order",
    "pct": "percent",
    "impr": "impressions",
    "conv": "conversion",
    "percentage": "percent",
    "canceled": "cancelled",
}
# Not "per": the value per order is not the value of an order.
_FILLER = {"of", "the", "a", "in", "for", "and"}
# Codes that are words too. In small letters they are the word, and "(ALL)" is
# hardly ever the money of Albania.
_ALSO_WORDS = {"BAM", "BOB", "CUP", "GEL", "MAD", "MOP", "PEN", "SOS", "TRY"}
_NEARLY_ALWAYS_WORDS = {"ALL", "TOP"}
_BRACKETS = re.compile(r"[(\[]([^()\[\]]*)[)\]]")
_LAST_WORD = re.compile(r"\s([A-Z]{3}|₹|€|£)$")
_OWNER = re.compile(r"['’]s\b")  # the customer's state is the customer state
_SEVERAL = re.compile(r"\b[A-Z]{2,}s\b")  # IDs and SKUs
# Each heading of a file is asked about once for every name that it could have.
_remembered = lru_cache(maxsize=8192)


def _is_letter(character: str) -> bool:
    """Vowel signs of Indian scripts belong to their word, unlike in \\w."""
    return character.isalnum() or unicodedata.category(character).startswith("M")


def _names_currency(text: str) -> bool:
    if text.lower() in SIGNS:
        return True
    code = currency_code(text)
    if code in _NEARLY_ALWAYS_WORDS or (code in _ALSO_WORDS and text != code):
        return False
    return code is not None


def _currency_part(header: str) -> tuple[str, str] | None:
    """(the text to take out, what it says). A code outside brackets only counts
    next to other writing, because ALL and TOP are codes as well."""
    for match in _BRACKETS.finditer(header):
        inside = match.group(1).strip()
        if _names_currency(inside):
            return match.group(0), inside
    match = _LAST_WORD.search(header.strip())
    if match and _names_currency(match.group(1)) and not header.isupper():
        return match.group(1), match.group(1)
    return None


def currency_in(header: str) -> str | None:
    """The one currency that a heading such as "Price (USD)" names."""
    part = _currency_part(header)
    return currency_code(part[1]) if part else None


def _split(header: str) -> tuple[str, ...]:
    """The words as they are written, in their own language."""
    part = _currency_part(header)
    text = header.replace(part[0], " ") if part else header
    text = unicodedata.normalize("NFKC", text)  # "№" and "Nº" are "No"
    text = _OWNER.sub("", text).replace("#", " number ").replace("%", " percent ")
    text = _SEVERAL.sub(lambda found: found.group().lower(), text)
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    spaced = "".join(letter if _is_letter(letter) else " " for letter in text)
    found = (_SHORT.get(word, word) for word in spaced.lower().split())
    return tuple(word for word in found if word not in _FILLER)


def _without_accents(found: Sequence[str]) -> str:
    """Only the accents of Latin letters. The signs of other scripts are vowels."""
    apart = unicodedata.normalize("NFKD", "".join(found).casefold())
    return "".join(letter for letter in apart if not "\u0300" <= letter <= "\u036f")


_ENGLISH = {
    _without_accents(_split(heading)): _split(name)
    for name, headings in HEADINGS.items()
    for heading in headings
}


@_remembered
def words(header: str) -> tuple[str, ...]:
    found = _split(header)
    return _ENGLISH.get(_without_accents(found), found)


_WHO_SUPPLIES = {"name", "id", "code", "number", "invoice", "bill", "gstin", "reference", "gst"}


def about_purchases(header: str) -> bool:
    """Whether a heading shows that the company bought something."""
    found = words(header)
    # Meesho calls the seller the supplier, as in "Supplier Discounted Price".
    if found[:1] == ("supplier",) and _WHO_SUPPLIES.issuperset(found[1:]):
        return True
    # Not "purchase" alone: Amazon calls the day of a sale the purchase date.
    bought = ("purchase order", "purchase invoice", "purchase bill")
    return any(phrase in " ".join(found) for phrase in bought)


def names_a_vendor(header: str) -> bool:
    """A vendor is who the company bought from, or the brand of what it sells."""
    found = words(header)
    return found[:1] == ("vendor",) and _WHO_SUPPLIES.issuperset(found[1:])


def same_name(header: str, name: str) -> bool:
    """The same letters, or the same words turned around as in "date of order"."""
    one, other = words(header), words(name)
    if not one:
        return False
    turned = " of " in header.lower() and sorted(one) == sorted(other)
    return turned or "".join(one) == "".join(other)


# --- Names that are nearly the same ---------------------------------------------

_TIMES = {"time", "datetime", "timestamp"}
_UNITS = {"rs", "inr", "rupee", "rupees", "usd", "eur", "gbp", "utc", "gmt", "ist"}
# In brackets these make another thing of it: the amount that was paid back is not
# the amount.
_ANOTHER_THING = {
    *("refund", "refunded", "return", "returned", "free", "target", "budget", "planned"),
    *("previous", "last", "balance", "due", "pending", "unpaid"),
}
_TAXES = {("tax",), ("gst",), ("vat",), ("cgst",), ("sgst",), ("igst",), ("cess",)}
_OFTEN_MISSPELT = (
    *("order", "product", "category", "quantity", "customer", "amount", "invoice", "payment"),
    *("discount", "revenue", "region", "price", "number", "salesperson", "description"),
    *("transaction", "channel", "currency", "status", "campaign", "supplier", "receipt"),
)
# One letter away from those, and right as they are.
_NO_MISTAKE = {
    *("produce", "invoiced", "priced", "prime", "pride", "prince", "states", "statue"),
    *("statues", "quantify", "supplied", "supplies"),
}


def _one_mistake(word: str, right: str) -> bool:
    """One letter that is missing, too many, wrong, or in the wrong place."""
    if word[0] != right[0] or abs(len(word) - len(right)) > 1:
        return False
    at = next((i for i, (a, b) in enumerate(zip(word, right, strict=False)) if a != b), None)
    if at is None:
        return True
    return (
        word[at + 1 :] == right[at:]
        or word[at:] == right[at + 1 :]
        or word[at + 1 :] == right[at + 1 :]
        or (word[at : at + 2] == right[at : at + 2][::-1] and word[at + 2 :] == right[at + 2 :])
    )


def _spelt_right(word: str) -> str:
    if word.startswith("costumer"):
        return word.replace("costumer", "customer")
    if len(word) < 4 or word in _NO_MISTAKE or _one_of_them(word) in _OFTEN_MISSPELT:
        return word
    return next((right for right in _OFTEN_MISSPELT if _one_mistake(word, right)), word)


def _one_of_them(word: str) -> str:
    """The singular. "Status" and "address" are none that could lose their s."""
    if word.endswith("ies") and len(word) > 4:
        return word.removesuffix("ies") + "y"
    if word == "ids" or (len(word) > 3 and word[-1] == "s" and word[-2] not in "sui"):
        return word[:-1]
    return word


def _joined(found: Sequence[str]) -> str:
    """Without the unit, and with "date and time" as the date that it is."""
    kept = ["date" if word in _TIMES else word for word in found if word not in _UNITS]
    kept = [word for place, word in enumerate(kept) if place == 0 or word != kept[place - 1]]
    return "".join(map(_spelt_right, kept or found))


@_remembered
def name_within(header: str) -> tuple[str, str]:
    """What is left of a heading without the words in brackets, units and mistakes:
    (as it is, in the singular). A single word such as Orders is a number of them,
    so its singular starts with "*"."""
    for match in _BRACKETS.finditer(header):
        inside = words(match.group(1))
        # "Date (2)" is the second column with that name.
        if inside in _TAXES or not _ANOTHER_THING.isdisjoint(inside) or "".join(inside).isdigit():
            return "", ""
    outside = re.sub(r"[(\[].*$", " ", _BRACKETS.sub(" ", header))
    found = words(outside) or words(header)
    single = tuple(map(_one_of_them, found))
    return _joined(found), ("*" if len(found) == 1 and single != found else "") + _joined(single)
