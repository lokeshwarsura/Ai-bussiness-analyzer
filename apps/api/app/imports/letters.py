"""Letters that were garbled or lost when a file was saved.

A spreadsheet that opens UTF-8 without its mark shows `Ã‰va` for `Éva`, and saves it
like that. This can be put right exactly. The usual CSV of Excel has no rupee sign and
no Indian letters, and writes a question mark for each. These are gone, so the person
is told.
"""

import re
from collections.abc import Iterable, Iterator
from typing import Any

from app.imports.parsing import LOST_SIGN, Cell

# Windows text as the bytes it came from. A spreadsheet keeps the five bytes that have
# no letter there.
_TO_BYTE = {
    ord(letter): byte
    for byte in range(0x80, 0xA0)
    if (letter := bytes([byte]).decode("cp1252", "ignore"))
}
# Three in a row, or one before a letter. "What? Me" and "Tea?" are questions.
_LOST_LETTER = re.compile(r"\?{3}|\?[^\W\d_]")


def mended(text: str) -> str:
    """The text before it was read with the wrong code page. Text that is right is
    never valid UTF-8 a second time, except for pairs that no word has."""
    if text.isascii():
        return text
    try:
        return text.translate(_TO_BYTE).encode("latin-1").decode("utf-8")
    except UnicodeError:
        return text


def mend(rows: Iterable[tuple[int, list[Any]]], found: list[tuple[str, str]]) -> Iterator:
    """The same rows with their text put right. The first repair is kept in `found`."""
    for number, cells in rows:
        for place, cell in enumerate(cells):
            if isinstance(cell, str) and (right := mended(cell)) != cell:
                cells[place] = right
                if not found:
                    found.append((cell.strip(), right.strip()))
        yield number, cells


def say_mended(found: tuple[str, str]) -> list[str]:
    pairs = enumerate(zip(*found, strict=False))
    first = next((place for place, (one, other) in pairs if one != other), 0)
    before, after = (_from(text, first) for text in found)
    return [
        f"The letters in this file were garbled when it was saved before. “{before}” is read as "
        f"“{after}”."
    ]


def _from(text: str, place: int) -> str:
    """A long text from a few words before the place that matters."""
    start = text.rfind(" ", 0, max(0, place - 10)) + 1
    return ("…" if start else "") + _short(text[start:])


def lost(kind: str, header: str, cells: Iterable[Cell], read_as: str) -> list[str]:
    """What the person has to know about a column with question marks."""
    marked = (cell for cell in cells if isinstance(cell, str) and "?" in cell)
    if kind == "money":
        return _lost_signs(header, [cell for cell in marked if LOST_SIGN.search(cell)], read_as)
    if kind in ("text", "ref"):
        return _lost_letters(header, [cell for cell in marked if _LOST_LETTER.search(cell)])
    return []


def _lost_signs(header: str, lost: list[str], read_as: str) -> list[str]:
    if not lost:
        return []
    such = "1 such amount is" if len(lost) == 1 else f"{len(lost):,} such amounts are"
    return [
        f"The sign of the currency was lost when this file was saved: {header} says "
        f"“{_short(lost[0])}”. {such} read {read_as}."
    ]


def _lost_letters(header: str, lost: list[str]) -> list[str]:
    if not lost:
        return []
    many = f"1 cell of {header} has" if len(lost) == 1 else f"{len(lost):,} cells of {header} have"
    return [
        f"{many} question marks in place of letters, such as “{_short(lost[0])}”. The letters were "
        "lost when this file was saved, so two names can look the same and count as one. Save it "
        "again as CSV UTF-8 or as .xlsx, and upload that file."
    ]


def _short(text: str) -> str:
    text = text.strip()
    return text if len(text) <= 40 else f"{text[:39]}…"
