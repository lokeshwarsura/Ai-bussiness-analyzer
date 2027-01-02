"""The report as an Excel file: one table on each sheet, with exact numbers."""

import io
import re
from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.metrics.figure import Comparison, Figure, Provenance
from app.reports import amounts
from app.reports.document import (
    DEMO,
    MISSING,
    Cell,
    Column,
    Document,
    Kind,
    Table,
    clean,
    shown_dates,
)

LONGEST_TEXT = 32_000
EXACT_DIGITS = 15
"""A spreadsheet keeps this many digits of a number and turns the rest into zeros."""

_TITLE = Font(name="Calibri", size=14, bold=True)
_HEADER = Font(name="Calibri", size=11, bold=True)
_HEADER_FILL = PatternFill("solid", start_color="E0EDEF")
_SOFT = Font(name="Calibri", size=11, color="4D5A5D")
_WARNING = Font(name="Calibri", size=11, bold=True, color="6B4A00")
_DAY = "d mmm yyyy"
_WIDTHS: dict[Kind, int] = {"text": 30, "date": 14, "money": 18, "estimate": 18}

FIGURE_COLUMNS = (
    ("Section", 16),
    ("Figure", 26),
    ("Value", 20),
    ("Unit", 10),
    ("Covers", 10),
    ("Covers of", 12),
    ("Period before", 20),
    ("Change", 14),
    ("Last year", 20),
    ("Change on last year", 20),
    ("Note", 70),
)
SOURCE_COLUMNS = (
    ("Section", 16),
    ("Figure or table", 26),
    ("What it means", 80),
    ("From", 14),
    ("To", 14),
    ("Rows used", 12),
    ("Rows are", 18),
    ("Rows left out", 60),
    ("Files", 60),
)


def _number(value: Cell) -> str:
    """With as many decimals as the value has. Excel shows the point of a format
    such as #,##0.### also when no decimals follow."""
    if not isinstance(value, Decimal):
        return "#,##0"
    places = max(0, -int(value.normalize().as_tuple().exponent))
    return f"#,##0.{'0' * places}" if places else "#,##0"


def _format(kind: Kind, currency: str) -> str:
    places = "0" * amounts.decimals(currency)
    match kind:
        case "money":
            return f"#,##0.{places}" if places else "#,##0"
        case "ratio":
            return "0.0%"
        case "whole_ratio":
            return "0%"
        case "change":
            return "+0.0%;-0.0%;0.0%"
        case "multiple":
            return '0.00"×"'
        case "date":
            return _DAY
    return "" if kind in ("count", "estimate") else "@"


def _put(sheet: Worksheet, row: int, column: int, value: Cell, number_format: str = "") -> Any:
    cell = sheet.cell(row, column)
    if isinstance(value, str):
        # Set by hand, because a text that starts with = would become a formula.
        # The quote mark keeps it a text when somebody edits the cell.
        cell.value, cell.data_type = clean(value)[:LONGEST_TEXT], "s"
        cell.quotePrefix = True
    elif isinstance(value, Decimal) and len(value.normalize().as_tuple().digits) > EXACT_DIGITS:
        cell.value, cell.data_type = format(value.normalize(), "f"), "s"
        cell.alignment = Alignment(horizontal="right")
    elif value is not None:
        cell.value = value
        cell.number_format = number_format or _number(value)
    return cell


def _heading(sheet: Worksheet, document: Document, title: str, notes: Iterable[str] = ()) -> int:
    """Writes the top of a sheet and gives the next free row."""
    _put(sheet, 1, 1, title).font = _TITLE
    lines = [f"{document.company}, {shown_dates(document)}", *notes]
    if document.is_demo:
        lines.insert(0, DEMO)
    for row, line in enumerate(lines, 2):
        _put(sheet, row, 1, line).font = _WARNING if line == DEMO else _SOFT
    return len(lines) + 3


def _header(sheet: Worksheet, row: int, titles: Iterable[tuple[str, int]]) -> None:
    for column, (title, width) in enumerate(titles, 1):
        cell = _put(sheet, row, column, title)
        cell.font, cell.fill = _HEADER, _HEADER_FILL
        cell.alignment = Alignment(wrap_text=True, vertical="top")
        sheet.column_dimensions[get_column_letter(column)].width = width
    sheet.freeze_panes = sheet.cell(row + 1, 1)


def _name(book: Workbook, title: str) -> str:
    """Excel allows 31 characters, without some signs, and no name twice."""
    plain = re.sub(r"[\[\]:*?/\\]", " ", title)[:31].strip(" '") or "Table"
    taken, name, number = {name.lower() for name in book.sheetnames}, plain, 2
    while name.lower() in taken:
        end = f" {number}"
        name, number = plain[: 31 - len(end)] + end, number + 1
    return name


def _about(sheet: Worksheet, document: Document) -> None:
    row = _heading(sheet, document, "Report")
    made = f"{amounts.day(document.made_at.date())}, {document.made_at:%H:%M}"
    facts = [
        ("Company", document.company),
        ("Period", shown_dates(document)),
        ("Amounts in", document.currency),
        ("Made", f"{made} ({document.timezone})"),
    ]
    for name, value in facts:
        _put(sheet, row, 1, name).font = _HEADER
        _put(sheet, row, 2, value)
        row += 1
    _header(sheet, row + 1, (("Table", 28), ("What it has", 90)))
    sheet.freeze_panes = None
    row += 2
    for table in (table for section in document.sections for table in section.tables):
        _put(sheet, row, 1, table.title)
        _put(sheet, row, 2, _content(table, document.currency))
        row += 1


def _content(table: Table, currency: str) -> str:
    if not table.rows:
        return table.reason or MISSING
    if table.total > len(table.rows):
        there, total = (
            amounts.written(number, "count", currency) for number in (len(table.rows), table.total)
        )
        return f"The first {there} of {total}."
    return amounts.plural(len(table.rows), "row", "rows", currency)


def _change(figure: Figure, comparison: Comparison | None) -> tuple[Cell, str]:
    if comparison is None or comparison.change is None:
        return None, ""
    if comparison.change_unit == "points":
        return comparison.change * 100, '+0.0" points";-0.0" points";0.0" points"'
    return comparison.change, _format("change", figure.currency or "USD")


def _figures(sheet: Worksheet, document: Document) -> None:
    row = _heading(sheet, document, "Figures")
    _header(sheet, row, FIGURE_COLUMNS)
    for section in document.sections:
        for figure in section.figures:
            row += 1
            currency = figure.currency or document.currency
            shape = _format(figure.unit, currency)
            before, last_year = (
                next((item for item in figure.comparisons if item.basis == basis), None)
                for basis in ("previous_period", "last_year")
            )
            units = {"money": currency, "ratio": "share", "multiple": "times", "count": "number"}
            values: list[tuple[Cell, str]] = [
                (section.title, ""),
                (figure.label, ""),
                (MISSING if figure.value is None else figure.value, shape),
                (units[figure.unit], ""),
                (figure.coverage, _format("ratio", currency)),
                (figure.coverage_of if figure.coverage is not None else None, ""),
                (before and before.value, shape),
                _change(figure, before),
                (last_year and last_year.value, shape),
                _change(figure, last_year),
                (figure.reason or _why_no_change(figure), ""),
            ]
            for column, (value, number_format) in enumerate(values, 1):
                _put(sheet, row, column, value, number_format)


def _why_no_change(figure: Figure) -> str | None:
    names = {"previous_period": "Period before", "last_year": "Last year"}
    reasons = [f"{names[item.basis]}: {item.reason}" for item in figure.comparisons if item.reason]
    return " ".join(reasons) or None


def _table(book: Workbook, document: Document, table: Table, notes: list[str]) -> None:
    sheet = book.create_sheet(_name(book, table.title))
    if table.total > len(table.rows):
        notes = [*notes, _content(table, document.currency)]
    top = _heading(sheet, document, table.title, notes)
    _header(sheet, top, [(_title(column, document), _width(column)) for column in table.columns])
    shapes = [_format(column.kind, document.currency) for column in table.columns]
    for row, values in enumerate(table.rows, top + 1):
        for number, (column, value, shape) in enumerate(
            zip(table.columns, values, shapes, strict=True), 1
        ):
            if value is None:
                value = "Not known" if column.kind == "change" else MISSING
            elif column.kind == "estimate" and isinstance(value, Decimal):
                value = amounts.estimate(value)
            _put(sheet, row, number, value, shape)
    last = get_column_letter(len(table.columns))
    sheet.auto_filter.ref = f"A{top}:{last}{top + len(table.rows)}"


def _title(column: Column, document: Document) -> str:
    if column.kind in ("money", "estimate"):
        return f"{column.title} ({document.currency})"
    return column.title


def _width(column: Column) -> int:
    return _WIDTHS.get(column.kind, 14)


def _sources(sheet: Worksheet, document: Document) -> None:
    row = _heading(sheet, document, "Where each figure comes from")
    _header(sheet, row, SOURCE_COLUMNS)
    for section in document.sections:
        origins = [
            *((figure.label, figure.provenance) for figure in section.figures),
            *((table.title, table.origin) for table in section.tables if table.origin),
        ]
        for name, origin in origins:
            row += 1
            for column, (value, shape) in enumerate(_source(section.title, name, origin), 1):
                _put(sheet, row, column, value, shape)


def _source(section: str, name: str, origin: Provenance) -> list[tuple[Cell, str]]:
    start: date | None = origin.period.start if origin.period else None
    end: date | None = origin.period.end if origin.period else None
    left_out = "; ".join(f"{item.reason}: {item.count}" for item in origin.excluded)
    files = "; ".join(f"{file.filename}, import {file.version}" for file in origin.uploads)
    return [
        (section, ""),
        (name, ""),
        (origin.definition, ""),
        (start, _DAY),
        (end, _DAY),
        (origin.records_used, "#,##0"),
        (origin.record_name, ""),
        (left_out or "None", ""),
        (files or "None", ""),
    ]


def write(document: Document) -> bytes:
    book = Workbook()
    book.properties.title = f"{clean(document.company)}, {shown_dates(document)}"
    book.properties.creator = "Business Analyzer"
    about = book.active
    about.title = "About"
    _about(about, document)
    _figures(book.create_sheet("Figures"), document)
    # Taken now, so that no table can get its name.
    sources = book.create_sheet("Sources")
    for section in document.sections:
        for table in section.tables:
            if table.rows:
                _table(book, document, table, [*section.notes, *table.notes])
    _sources(sources, document)
    book.move_sheet(sources, offset=len(book.sheetnames))
    file = io.BytesIO()
    book.save(file)
    return file.getvalue()
