"""Reads CSV and Excel files into rows, numbered as the user sees them."""

import csv
import io
import itertools
import re
import zipfile
import zlib
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from app.imports import letters
from app.imports.parsing import Cell, as_body, is_blank
from app.imports.values import fits_one
from app.imports.workbook import FileProblem, open_workbook, sheet_rows

MAX_COLUMNS = 200
MAX_LINE = 1024 * 1024

Row = tuple[int, list[Cell]]


@dataclass
class Table:
    sheets: list[str]
    sheet: str | None
    headers: list[str]
    rows: Iterator[Row]
    # The row that holds the column names, and the first rows to choose it from.
    heading_row: int = 1
    top_rows: list[tuple[int, str]] = field(default_factory=list)
    # What to tell the person when that row does not look like names.
    doubt: str | None = None
    # The first text that was put right, before and after.
    repaired: list[tuple[str, str]] = field(default_factory=list)

    @property
    def garbled(self) -> tuple[str, str] | None:
        return self.repaired[0] if self.repaired else None


@dataclass
class Book:
    """An opened file. Each call of `table` reads it from the start."""

    sheets: list[str]
    rows_of: Callable[[str | None], Iterator[Row]]

    def table(self, sheet: str | None = None, heading_row: int | None = None) -> Table:
        chosen = sheet or (self.sheets[0] if self.sheets else None)
        if chosen is not None and chosen not in self.sheets:
            raise FileProblem(f"There is no sheet called {chosen}.")
        repaired: list[tuple[str, str]] = []
        rows = letters.mend(self.rows_of(chosen), repaired)
        table = _with_headers(rows, self.sheets, chosen, heading_row)
        table.repaired = repaired
        return table


def open_book(filename: str, content: bytes) -> Book:
    if not content:
        raise FileProblem("This file is empty.")
    name = filename.lower()
    if content[:4] == b"PK\x03\x04":
        return _open_excel(content)
    if content[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise FileProblem("This is an old or protected Excel file. Save it as .xlsx or CSV.")
    if content[:5] == b"%PDF-":
        raise FileProblem("This is a PDF. Export the same report as a CSV or Excel (.xlsx) file.")
    # Many systems give text the name of an old Excel file, because Excel opens it.
    if name.endswith((".csv", ".tsv", ".txt", ".xls")):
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


def _mostly_names(cells: list[Cell]) -> bool:
    return sum(map(_can_be_a_name, cells)) > len(cells) / 2


def find_heading(first: list[Row]) -> int:
    """The first wide row that holds mostly names. Reports often start with the name
    of the company and a period, which are narrower than the table."""
    filled = [(number, [cell for cell in cells if not is_blank(cell)]) for number, cells in first]
    # Not the widest row of all: commas without quotes make single rows too wide.
    widths = sorted((len(cells) for _, cells in filled), reverse=True)
    width = widths[min(1 + len(widths) // 25, len(widths) - 1)]
    wide = [(number, cells) for number, cells in filled if len(cells) >= WIDE * width]
    return next(
        (number for number, cells in wide if _mostly_names(cells)),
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
        label = (as_body(cell) or f"Column {position}")[:120]
        unique, copy = label, 2
        while unique in headers:
            unique, copy = f"{label} ({copy})", copy + 1
        headers.append(unique)
    doubt = None
    if not _mostly_names([cell for cell in cells if not is_blank(cell)]):
        doubt = (
            f"Row {number} was taken for the column names and is not imported, but it looks "
            "like data. If your file has no column names, add a row with names at the top."
        )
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
        doubt=doubt,
    )


def _data_rows(rows: Iterator[Row], width: int) -> Iterator[Row]:
    for number, cells in rows:
        if all(is_blank(cell) for cell in cells):
            continue
        yield number, (cells + [None] * width)[:width]


# --- CSV ----------------------------------------------------------------------

_PAGE = re.compile(r"\s*<(\?xml|!doctype|!--|html|head|body|meta|style|table)\b", re.IGNORECASE)
# Western languages do not put four of these in a row. Other alphabets, read with
# the Western code page, do it in nearly every word.
_MISREAD = re.compile("[\u00a1-\u00ff]{4,}")


def _two_bytes_each(content: bytes) -> str | None:
    """UTF-16 without the mark at its start has a zero in every second byte."""
    sample = content[:4096]
    first, second = sample[0::2].count(0), sample[1::2].count(0)
    if max(first, second) < len(sample) / 10:
        return None
    if first <= second / 20:
        return "utf-16-le"
    return "utf-16-be" if second <= first / 20 else None


def _decode(content: bytes) -> tuple[str, str]:
    """The text, and the encoding that fits it."""
    if content[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings = ("utf-16",)
    elif found := _two_bytes_each(content):
        encodings = (found,)
    else:
        encodings = ("utf-8-sig", "cp1252")
    for encoding in encodings:
        try:
            text = content.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\x00" in text:
            continue
        if encoding == "cp1252" and len(set(_MISREAD.findall(text[:200_000]))) >= 3:
            raise FileProblem(
                "The letters in this file cannot be read for certain. Save it again as "
                "CSV UTF-8 or as .xlsx."
            )
        return text, encoding
    raise FileProblem("This file is not readable text. Export it again as CSV (UTF-8).")


def _delimiter(lines: list[str]) -> str | None:
    """The delimiter that splits the most lines into the same number of columns.
    The first lines can be a title without any."""
    best, best_score = None, (0, 0)
    for candidate in (",", ";", "\t", "|", "~", "^"):
        widths = Counter(len(row) for row in csv.reader(lines, delimiter=candidate))
        for width, times in widths.items():
            if width > 1 and (times, width) > best_score:
                best, best_score = candidate, (times, width)
    return best


def _layout(text: str) -> tuple[str, bool]:
    """The delimiter, and whether every whole row is put into quotation marks."""
    lines = text[:65_536].splitlines()[:60]
    if found := _delimiter(lines):
        return found, False
    inner = [row[0] for row in csv.reader(lines) if row]
    if found := _delimiter(inner):
        widths = {len(row) for row in csv.reader(inner, delimiter=found)}
        if len(widths) == 1:
            return found, True
    return ",", False


def _left_open(lines: list[str], delimiter: str) -> bool:
    """Whether a quotation mark in this row is not closed where its cell ends. The
    rows below would then be read as a part of that cell."""
    if len(lines) == 1:
        if lines[0].count('"') % 2 == 0:
            return False
        # It is open when one more line still belongs to the same row.
        return sum(1 for _ in csv.reader([*lines, "x"], delimiter=delimiter)) == 1
    try:
        for _ in csv.reader(lines, delimiter=delimiter, strict=True):
            pass
    except csv.Error:
        return True
    return False


def _never_closed(number: int) -> str:
    return (
        f"A quotation mark in row {number} is never closed, so the rows below it cannot be "
        "told apart. Close it or remove it, and upload the file again."
    )


def _open_csv(content: bytes) -> Book:
    text, encoding = _decode(content)
    if _PAGE.match(text):
        raise FileProblem(
            "This is a web page or XML with the name of a table. Open it in Excel and save "
            "it as .xlsx."
        )
    delimiter, wrapped = _layout(text)
    del text  # read again piece by piece, because a whole text takes four times the file

    def lines() -> Iterator[str]:
        opened = io.TextIOWrapper(io.BytesIO(content), encoding, newline="")
        for number, line in enumerate(opened, start=1):
            if len(line) > MAX_LINE:
                raise FileProblem(f"Row {number} of this CSV is too long.")
            yield line

    def rows(_: str | None) -> Iterator[Row]:
        of_this_row: list[str] = []

        def kept() -> Iterator[str]:
            for line in lines():
                of_this_row.append(line)
                yield line

        reader = csv.reader(kept(), delimiter=delimiter)
        for number in itertools.count(1):
            of_this_row.clear()
            try:
                cells = next(reader, None)
            except csv.Error as problem:
                if len(of_this_row) == 1:
                    raise FileProblem(f"This CSV is damaged near row {number}.") from problem
                raise FileProblem(_never_closed(number)) from problem
            if cells is None:
                return
            if _left_open(of_this_row, delimiter):
                raise FileProblem(_never_closed(number))
            if wrapped and len(cells) == 1:
                inner = csv.reader(cells[0].splitlines(keepends=True), delimiter=delimiter)
                cells = next(inner, [])
            yield number, list(cells)

    return Book(sheets=[], rows_of=rows)


# --- Excel --------------------------------------------------------------------


def _open_excel(content: bytes) -> Book:
    try:
        workbook = open_workbook(content)
        sheets = [item.title for item in workbook.worksheets if item.sheet_state == "visible"]
        if not sheets:
            raise FileProblem("This Excel file has no visible sheets.")
    except FileProblem as problem:
        if found := _another_kind(content):
            raise FileProblem(found) from problem
        raise
    return Book(sheets=sheets, rows_of=lambda sheet: sheet_rows(workbook, sheet))


def _another_kind(content: bytes) -> str | None:
    """What a zipped file is, when it is no workbook that can be read."""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as archive:
            names = set(archive.namelist())
            start = b""
            if "xl/workbook.xml" in names:
                with archive.open("xl/workbook.xml") as part:
                    start = part.read(4096)
    except (zipfile.BadZipFile, OSError, RuntimeError, NotImplementedError, zlib.error):
        return None
    if "xl/workbook.bin" in names:
        return "This is a binary workbook (.xlsb). Save it in Excel as .xlsx."
    if b"purl.oclc.org/ooxml" in start:
        return (
            "This workbook was saved as Strict Open XML. In Excel choose Save as, and then "
            "“Excel Workbook (.xlsx)”."
        )
    if "mimetype" in names:
        return "This is a file of LibreOffice or OpenOffice. Save it there as .xlsx or CSV."
    if not any(name.startswith("xl/") for name in names):
        return "This is no Excel file. Upload a CSV or Excel (.xlsx) file."
    return None
