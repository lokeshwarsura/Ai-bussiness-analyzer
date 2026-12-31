"""Reads CSV and Excel files into rows, numbered as the user sees them."""

import csv
import io
import zipfile
from collections.abc import Iterator
from dataclasses import dataclass

from openpyxl import load_workbook
from openpyxl.utils.exceptions import InvalidFileException

from app.imports.parsing import Cell, as_text, is_blank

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


def read_table(filename: str, content: bytes, sheet: str | None = None) -> Table:
    if not content:
        raise FileProblem("This file is empty.")
    name = filename.lower()
    if content[:4] == b"PK\x03\x04":
        return _read_excel(content, sheet)
    if content[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" or name.endswith(".xls"):
        raise FileProblem("This is an old or protected Excel file. Save it as .xlsx or CSV.")
    if name.endswith((".csv", ".tsv", ".txt")):
        return _read_csv(content)
    raise FileProblem("Upload a CSV or Excel (.xlsx) file.")


def _with_headers(rows: Iterator[Row], sheets: list[str], sheet: str | None) -> Table:
    for _, cells in rows:
        while cells and is_blank(cells[-1]):
            cells.pop()
        if cells:
            break
    else:
        raise FileProblem("This file has no rows.")
    if len(cells) > MAX_COLUMNS:
        raise FileProblem(f"This file has more than {MAX_COLUMNS} columns.")

    headers: list[str] = []
    for position, cell in enumerate(cells, start=1):
        label = (as_text(cell, 10_000) or f"Column {position}")[:120]
        unique, copy = label, 2
        while unique in headers:
            unique, copy = f"{label} ({copy})", copy + 1
        headers.append(unique)
    return Table(sheets=sheets, sheet=sheet, headers=headers, rows=_data_rows(rows, len(headers)))


def _data_rows(rows: Iterator[Row], width: int) -> Iterator[Row]:
    for number, cells in rows:
        if all(is_blank(cell) for cell in cells):
            continue
        yield number, (cells + [None] * width)[:width]


# --- CSV ----------------------------------------------------------------------


def _decode(content: bytes) -> str:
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
            return text
    raise FileProblem("This file is not readable text. Export it again as CSV (UTF-8).")


def _delimiter(text: str) -> str:
    """The delimiter that splits the first lines into the most even columns."""
    lines = text[:65_536].splitlines()[:30]
    best, best_score = ",", (0, 0)
    for candidate in (",", ";", "\t", "|"):
        widths = [len(row) for row in csv.reader(lines, delimiter=candidate) if row]
        if not widths or widths[0] < 2:
            continue
        score = (sum(width == widths[0] for width in widths), widths[0])
        if score > best_score:
            best, best_score = candidate, score
    return best


def _read_csv(content: bytes) -> Table:
    text = _decode(content)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=_delimiter(text))

    def rows() -> Iterator[Row]:
        try:
            for number, cells in enumerate(reader, start=1):
                yield number, list(cells)
        except csv.Error as problem:
            raise FileProblem(f"This CSV is damaged near row {reader.line_num}.") from problem

    return _with_headers(rows(), sheets=[], sheet=None)


# --- Excel --------------------------------------------------------------------


def _read_excel(content: bytes, sheet: str | None) -> Table:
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
    chosen = sheet or sheets[0]
    if chosen not in sheets:
        raise FileProblem(f"There is no sheet called {chosen}.")
    worksheet = workbook[chosen]
    worksheet.reset_dimensions()

    def rows() -> Iterator[Row]:
        for number, cells in enumerate(worksheet.iter_rows(values_only=True), start=1):
            yield number, list(cells)

    return _with_headers(rows(), sheets=sheets, sheet=chosen)
