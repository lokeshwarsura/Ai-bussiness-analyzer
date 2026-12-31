"""Reads CSV and Excel files into rows, numbered as the user sees them."""

import csv
import io
import itertools
import re
import zipfile
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.imports.parsing import Cell, as_text, is_blank
from app.imports.values import fits_one

MAX_COLUMNS = 200
MAX_UNZIPPED_BYTES = 400 * 1024 * 1024

Row = tuple[int, list[Cell]]


class FileProblem(ValueError):
    """The file as a whole cannot be used. The message is shown to the user."""


@dataclass
class Table:
    sheets: list[str]
    sheet: str | None
    headers: list[str]
    rows: Iterator[Row]
    # The row that holds the column names, and the first rows to choose it from.
    heading_row: int = 1
    top_rows: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class Book:
    """An opened file. Each call of `table` reads it from the start."""

    sheets: list[str]
    rows_of: Callable[[str | None], Iterator[Row]]

    def table(self, sheet: str | None = None, heading_row: int | None = None) -> Table:
        chosen = sheet or (self.sheets[0] if self.sheets else None)
        if chosen is not None and chosen not in self.sheets:
            raise FileProblem(f"There is no sheet called {chosen}.")
        return _with_headers(self.rows_of(chosen), self.sheets, chosen, heading_row)


def open_book(filename: str, content: bytes) -> Book:
    if not content:
        raise FileProblem("This file is empty.")
    name = filename.lower()
    if content[:4] == b"PK\x03\x04":
        return _open_excel(content)
    if content[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or name.endswith(".xls"):
        raise FileProblem("This is an old or protected Excel file. Save it as .xlsx or CSV.")
    if name.endswith((".csv", ".tsv", ".txt")):
        return _open_csv(content)
    raise FileProblem("Upload a CSV or Excel (.xlsx) file.")


def read_table(
    filename: str, content: bytes, sheet: str | None = None, heading_row: int | None = None
) -> Table:
    return open_book(filename, content).table(sheet, heading_row)


# --- Headings -----------------------------------------------------------------

# How far down the column names can be, and how much of the width they must fill.
LOOK_DOWN = 50
WIDE = 0.6
_YEAR = re.compile(r"(19|20)\d\d")


def _can_be_a_name(cell: Cell) -> bool:
    if _YEAR.fullmatch(str(cell).strip()):
        return True
    return isinstance(cell, str) and not fits_one("date", cell) and not fits_one("money", cell)


def find_heading(first: list[Row]) -> int:
    """The first wide row that holds mostly names. Reports often start with the name
    of the company and a period, which are narrower than the table."""
    filled = [(number, [cell for cell in cells if not is_blank(cell)]) for number, cells in first]
    # Not the widest row of all: commas without quotes make single rows too wide.
    widths = sorted((len(cells) for _, cells in filled), reverse=True)
    width = widths[min(1 + len(widths) // 25, len(widths) - 1)]
    wide = [(number, cells) for number, cells in filled if len(cells) >= WIDE * width]
    return next(
        (number for number, cells in wide if sum(map(_can_be_a_name, cells)) > len(cells) / 2),
        wide[0][0],
    )


def _with_headers(
    rows: Iterator[Row], sheets: list[str], sheet: str | None, heading_row: int | None
) -> Table:
    first = [
        (number, cells)
        for number, cells in itertools.islice(rows, LOOK_DOWN)
        if not all(is_blank(cell) for cell in cells)
    ]
    if not first:
        # A sheet can start with many empty rows.
        first = list(
            itertools.islice(
                (row for row in rows if not all(is_blank(cell) for cell in row[1])), LOOK_DOWN
            )
        )
    if not first:
        raise FileProblem("This file has no rows.")
    number = heading_row or find_heading(first)
    cells = next((list(cells) for found, cells in first if found == number), None)
    if cells is None:
        raise FileProblem(f"Row {number} is empty or too far down to hold the column names.")
    while is_blank(cells[-1]):
        cells.pop()
    if len(cells) > MAX_COLUMNS:
        raise FileProblem(f"This file has more than {MAX_COLUMNS} columns.")

    headers: list[str] = []
    for position, cell in enumerate(cells, start=1):
        label = (as_text(cell, 10_000) or f"Column {position}")[:120]
        unique, copy = label, 2
        while unique in headers:
            unique, copy = f"{label} ({copy})", copy + 1
        headers.append(unique)
    below = itertools.chain((row for row in first if row[0] > number), rows)
    return Table(
        sheets=sheets,
        sheet=sheet,
        headers=headers,
        rows=_data_rows(below, len(headers)),
        heading_row=number,
        top_rows=[
            (found, ", ".join(str(cell).strip()[:40] for cell in cells if not is_blank(cell))[:160])
            for found, cells in first
        ],
    )


def _data_rows(rows: Iterator[Row], width: int) -> Iterator[Row]:
    for number, cells in rows:
        if all(is_blank(cell) for cell in cells):
            continue
        yield number, (cells + [None] * width)[:width]


# --- CSV ----------------------------------------------------------------------


def _decode(content: bytes) -> tuple[str, str]:
    """The text, and the encoding that fits it."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings = ("utf-16",)
    else:
        encodings = ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" not in text:
            return text, encoding
    raise FileProblem("This file is not readable text. Export it again as CSV (UTF-8).")


def _delimiter(text: str) -> str:
    """The delimiter that splits the most lines into the same number of columns.
    The first lines can be a title without any."""
    lines = text[:65_536].splitlines()[:60]
    best, best_score = ",", (0, 0)
    for candidate in (",", ";", "\t", "|"):
        widths = Counter(len(row) for row in csv.reader(lines, delimiter=candidate))
        for width, times in widths.items():
            if width > 1 and (times, width) > best_score:
                best, best_score = candidate, (times, width)
    return best


def _open_csv(content: bytes) -> Book:
    text, encoding = _decode(content)
    delimiter = _delimiter(text)
    del text  # read again piece by piece, because a whole text takes four times the file

    def rows(_: str | None) -> Iterator[Row]:
        reader = csv.reader(
            io.TextIOWrapper(io.BytesIO(content), encoding, newline=""), delimiter=delimiter
        )
        try:
            for number, cells in enumerate(reader, start=1):
                yield number, list(cells)
        except csv.Error as problem:
            raise FileProblem(f"This CSV is damaged near row {reader.line_num}.") from problem

    return Book(sheets=[], rows_of=rows)


# --- Excel --------------------------------------------------------------------


def _open_excel(content: bytes) -> Book:
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNZIPPED_BYTES:
                raise FileProblem("This Excel file is too large once opened. Upload it as CSV.")
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, ValueError, OSError) as problem:
        if isinstance(problem, FileProblem):
            raise
        raise FileProblem(
            "This Excel file could not be opened. Save it as .xlsx again."
        ) from problem

    sheets = [item.title for item in workbook.worksheets if item.sheet_state == "visible"]
    if not sheets:
        raise FileProblem("This Excel file has no visible sheets.")

    def rows(sheet: str | None) -> Iterator[Row]:
        worksheet = workbook[sheet]
        worksheet.reset_dimensions()
        for number, cells in enumerate(worksheet.iter_rows(values_only=True), start=1):
            yield number, list(cells)

    return Book(sheets=sheets, rows_of=rows)
