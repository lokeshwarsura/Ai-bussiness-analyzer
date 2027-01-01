"""The words in a column heading: InvoiceNo, invoice_no and Invoice No. are one name."""

import re
import unicodedata

from app.imports.parsing import currency_code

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


def _is_letter(character: str) -> bool:
    """Vowel signs of Indian scripts belong to their word, unlike in \\w."""
    return character.isalnum() or unicodedata.category(character).startswith("M")


def _names_currency(text: str) -> bool:
    if text.lower() in ("$", "¥", "rs", "rs."):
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


def words(header: str) -> tuple[str, ...]:
    part = _currency_part(header)
    text = header.replace(part[0], " ") if part else header
    text = text.replace("#", " number ").replace("%", " percent ")
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    text = re.sub(r"([A-Z]+)([A-Z][a-z])", r"\1 \2", text)
    spaced = "".join(letter if _is_letter(letter) else " " for letter in text)
    found = (_SHORT.get(word, word) for word in spaced.lower().split())
    return tuple(word for word in found if word not in _FILLER)


def about_purchases(header: str) -> bool:
    """Whether a heading shows that the company bought something."""
    # Not "purchase" alone: Amazon calls the day of a sale the purchase date.
    bought = ("supplier", "purchase order", "purchase invoice", "purchase bill")
    return any(phrase in " ".join(words(header)) for phrase in bought)


def same_name(header: str, name: str) -> bool:
    """The same letters, or the same words turned around as in "date of order"."""
    one, other = words(header), words(name)
    if not one:
        return False
    turned = " of " in header.lower() and sorted(one) == sorted(other)
    return turned or "".join(one) == "".join(other)
