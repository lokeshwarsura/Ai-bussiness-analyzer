"""The report as a PDF, for reading and handing over.

Long tables show their first rows here. The workbook has the rest.
"""

from collections.abc import Iterable
from datetime import date
from decimal import Decimal
from pathlib import Path

from fpdf import FPDF, XPos, YPos
from fpdf.fonts import FontFace

from app.metrics.figure import Comparison, Figure, Provenance
from app.reports import amounts
from app.reports.document import (
    DEMO,
    MISSING,
    Cell,
    Column,
    Document,
    Section,
    Table,
    clean,
    shown_dates,
)

FONTS = Path(__file__).parent / "fonts"
ROWS = 10
WHOLE = 14
"""A table with this many rows is not worth cutting."""
UNKNOWN = (
    "Some names have letters that this file cannot show, such as Chinese or Arabic. They are boxes "
    "here. The workbook has them."
)

INK, SOFT, ACCENT = (29, 38, 40), (77, 90, 93), (14, 98, 115)
LINE, WARN_GROUND, WARN_INK = (217, 223, 224), (252, 241, 216), (107, 74, 0)
MARGIN, WIDTH = 16.0, 210.0 - 2 * 16.0
NARROWEST_TEXT = 34.0
# Joins and selects letters, and is never seen itself.
_INVISIBLE = {"\u200c", "\u200d", "\ufe0e", "\ufe0f", "\u00ad"}


class _Pdf(FPDF):
    def __init__(self, document: Document) -> None:
        super().__init__(format="A4", unit="mm")
        self.document = document
        self.add_font("plex", "", FONTS / "IBMPlexSans-Regular.ttf")
        self.add_font("plex", "B", FONTS / "IBMPlexSans-SemiBold.ttf")
        self.add_font("devanagari", "", FONTS / "IBMPlexSansDevanagari-Regular.ttf")
        self.set_fallback_fonts(["devanagari"], exact_match=False)
        self.set_text_shaping(True)
        self.known = _INVISIBLE | {chr(code) for font in self.fonts.values() for code in font.cmap}
        self.complete = True
        self.set_margins(MARGIN, 14, MARGIN)
        self.set_auto_page_break(True, 18)
        self.set_lang("en-GB")
        self.set_creator("Business Analyzer")
        self.set_title(f"{clean(document.company)}, {shown_dates(document)}")
        self.set_creation_date(document.made_at)

    def say(self, text: str) -> str:
        """Text as it can be printed. Remembers whether a letter is missing."""
        text = clean(text)
        if not self.known.issuperset(text):
            self.complete = False
        return text

    def look(self, size: float, bold: bool = False, color: tuple[int, int, int] = INK) -> None:
        self.set_font("plex", "B" if bold else "", size)
        self.set_text_color(*color)

    def line_of(self, text: str, height: float, **options) -> None:
        self.multi_cell(
            0, height, self.say(text), align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT, **options
        )

    def header(self) -> None:
        if self.document.is_demo:
            self.look(9, bold=True, color=WARN_INK)
            self.set_fill_color(*WARN_GROUND)
            self.cell(0, 7, DEMO, fill=True, new_x=XPos.LMARGIN, new_y=YPos.NEXT, align="L")
            self.ln(3)
        if self.page_no() > 1:
            self.look(8, color=SOFT)
            self.cell(
                0,
                5,
                self.say(f"{self.document.company}, {shown_dates(self.document)}"),
                new_x=XPos.LMARGIN,
                new_y=YPos.NEXT,
            )
            self.ln(3)

    def footer(self) -> None:
        made = self.document.made_at
        self.set_y(-13)
        self.look(8, color=SOFT)
        self.cell(
            WIDTH / 2,
            5,
            f"Made on {amounts.day(made.date())}, {made:%H:%M} ({self.document.timezone})",
        )
        self.cell(WIDTH / 2, 5, f"Page {self.page_no()}", align="R")

    def keep_together(self, height: float) -> None:
        """Starts a new page rather than leave a heading alone at the bottom."""
        if self.will_page_break(height):
            self.add_page()


def write(document: Document) -> bytes:
    pdf = _render(document, warn=False)
    if not pdf.complete:
        pdf = _render(document, warn=True)
    return bytes(pdf.output())


def _render(document: Document, *, warn: bool) -> _Pdf:
    pdf = _Pdf(document)
    pdf.add_page()
    pdf.look(20, bold=True)
    pdf.line_of(document.company, 9)
    pdf.look(12, color=SOFT)
    pdf.line_of(shown_dates(document), 7)
    if warn:
        pdf.ln(2)
        pdf.look(9)
        pdf.line_of(UNKNOWN, 4.6)
    for section in document.sections:
        _section(pdf, section, document)
    _sources(pdf, document)
    return pdf


def _section(pdf: _Pdf, section: Section, document: Document) -> None:
    pdf.ln(7)
    pdf.keep_together(45)
    pdf.look(15, bold=True, color=ACCENT)
    pdf.start_section(section.title)
    pdf.line_of(section.title, 8)
    _notes(pdf, section.notes)
    if section.figures:
        pdf.ln(1)
        _figures(pdf, section.figures, document.currency)
    for table in section.tables:
        if table.rows:
            _table(pdf, table, document.currency)
    missing = [table for table in section.tables if not table.rows]
    if missing:
        pdf.ln(3)
        pdf.keep_together(12)
        for table in missing:
            pdf.look(9, color=SOFT)
            pdf.line_of(f"{table.title}: {table.reason or MISSING}", 4.8)


def _notes(pdf: _Pdf, notes: Iterable[str]) -> None:
    pdf.look(9, color=SOFT)
    for note in notes:
        pdf.line_of(note, 4.6)


def _change(figure: Figure, comparison: Comparison | None, currency: str) -> str:
    if comparison is None or comparison.value is None:
        return "Not known"
    if comparison.change is None:
        before = amounts.written(comparison.value, figure.unit, figure.currency or currency)
        return f"Was {before}"
    return amounts.change(comparison.change, comparison.change_unit, currency)


def _figures(pdf: _Pdf, figures: list[Figure], currency: str) -> None:
    compared = any(figure.comparisons for figure in figures)
    columns = [Column("Figure"), Column("Value", "money")]
    if compared:
        columns += [Column("On the period before", "change"), Column("On last year", "change")]
    rows, below = [], {}
    for figure in figures:
        by_basis = {item.basis: item for item in figure.comparisons}
        row = [
            figure.label,
            MISSING
            if figure.value is None
            else amounts.written(figure.value, figure.unit, figure.currency or currency),
        ]
        if compared:
            changes = ("previous_period", "last_year")
            row += [_change(figure, by_basis.get(basis), currency) for basis in changes]
        if figure.value is None:
            row[2:] = [""] * len(row[2:])
            below[len(rows)] = figure.reason or ""
        elif figure.coverage is not None:
            covers = amounts.written(figure.coverage, "ratio", currency)
            below[len(rows)] = f"Covers {covers} of {figure.coverage_of}"
        rows.append(row)
    _grid(pdf, columns, rows, below)


def _shown(value: Cell, column: Column, currency: str) -> str:
    if value is None:
        return "Not known" if column.kind == "change" else MISSING
    if isinstance(value, str):
        return value
    if isinstance(value, date):
        return amounts.day(value)
    if column.kind == "change":
        return amounts.change(Decimal(value), "ratio", currency)
    if column.kind in ("text", "date"):
        return str(value)
    return amounts.written(value, column.kind, currency)


def _table(pdf: _Pdf, table: Table, currency: str) -> None:
    pdf.ln(5)
    pdf.keep_together(75 if table.chart else 32)
    pdf.look(11, bold=True)
    pdf.line_of(table.title, 6)
    _notes(pdf, table.notes)
    if table.chart:
        _chart(pdf, table, currency)
        if len(table.rows) > WHOLE:
            _notes(pdf, ["The workbook has every amount."])
            return
    pdf.ln(1)
    kept = [place for place, column in enumerate(table.columns) if not column.only_in_workbook]
    columns = [table.columns[place] for place in kept]
    rows = [
        [_shown(values[place], table.columns[place], currency) for place in kept]
        for values in table.rows[: WHOLE if len(table.rows) <= WHOLE else ROWS]
    ]
    _grid(pdf, columns, rows)
    if table.total > len(rows):
        shown, total = (
            amounts.written(number, "count", currency) for number in (len(rows), table.total)
        )
        _notes(pdf, [f"The first {shown} of {total}. The workbook has more."])


def _widths(pdf: _Pdf, columns: list[Column], rows: list[list[str]]) -> tuple[float, list[float]]:
    """A size at which no number is broken over two lines, and the widths for it."""
    padding = 3.8
    size, widths = 9.0, []
    for size in (9.0, 8.0, 7.0, 6.0):
        widths = []
        for place, column in enumerate(columns):
            pdf.look(size, bold=True)
            words = [pdf.get_string_width(clean(word)) for word in column.title.split()]
            pdf.look(size)
            cells = [pdf.get_string_width(clean(row[place])) for row in rows]
            if column.kind == "text":
                widths.append(min(max([*words, *cells]), NARROWEST_TEXT) + padding)
            else:
                widths.append(max([*words, *cells]) + padding)
        if sum(widths) <= WIDTH:
            break
    spare = max(0.0, WIDTH - sum(widths))
    texts = [place for place, column in enumerate(columns) if column.kind == "text"]
    if texts:
        wanted = {
            place: max(
                [pdf.get_string_width(clean(row[place])) + padding for row in rows]
                + [widths[place]]
            )
            for place in texts
        }
        for place in texts:
            more = min(spare / len(texts), wanted[place] - widths[place])
            widths[place] += more
        spare = max(0.0, WIDTH - sum(widths))
    # What is left goes to every column alike, so that the table fills the page.
    total = sum(widths)
    return size, [width + spare * width / total for width in widths]


def _grid(
    pdf: _Pdf, columns: list[Column], rows: list[list[str]], below: dict[int, str] | None = None
) -> None:
    size, widths = _widths(pdf, columns, rows)
    aligns = tuple("L" if column.kind in ("text", "date") else "R" for column in columns)
    pdf.look(size)
    pdf.set_draw_color(*LINE)
    pdf.set_line_width(0.2)
    with pdf.table(
        width=WIDTH,
        col_widths=tuple(widths),
        text_align=aligns,
        line_height=size * 0.5,
        padding=(1.1, 1.4, 1.1, 1.4),
        borders_layout="HORIZONTAL_LINES",
        headings_style=FontFace(emphasis="BOLD", color=SOFT),
        v_align="T",
        align="L",
    ) as grid:
        heading = grid.row()
        for column in columns:
            heading.cell(column.title)
        for number, values in enumerate(rows):
            row = grid.row()
            for value in values:
                row.cell(pdf.say(value))
            if below and number in below:
                grid.row().cell(
                    pdf.say(below[number]), colspan=len(columns), style=FontFace(color=SOFT)
                )


def _chart(pdf: _Pdf, table: Table, currency: str) -> None:
    """Bars for each day, week or month. The table or the workbook has the amounts."""
    day_at, amount_at = table.chart or (0, 1)
    values = [Decimal(row[amount_at] or 0) for row in table.rows]  # type: ignore[arg-type]
    top, bottom = max([*values, Decimal(0)]), min([*values, Decimal(0)])
    if top == bottom:
        return
    height, left = 34.0, pdf.l_margin
    pdf.ln(2)
    pdf.look(8, color=SOFT)
    pdf.cell(0, 4, f"Highest: {amounts.written(top, 'money', currency)}", new_y=YPos.NEXT)
    start = pdf.get_y() + 1
    scale = height / float(top - bottom)
    zero = start + float(top) * scale
    step = WIDTH / len(values)
    gap = min(1.0, step * 0.25)
    with pdf.local_context(fill_color=ACCENT):
        for place, value in enumerate(values):
            size = abs(float(value)) * scale
            y = zero - size if value > 0 else zero
            if size:
                pdf.rect(left + place * step, y, step - gap, size, style="F")
    pdf.set_draw_color(*SOFT)
    pdf.set_line_width(0.2)
    pdf.line(left, zero, left + WIDTH, zero)
    pdf.set_y(start + height + 1)
    first, last = (table.rows[place][day_at] for place in (0, -1))
    pdf.look(8, color=SOFT)
    pdf.cell(WIDTH / 2, 4, _shown(first, table.columns[day_at], currency))
    pdf.cell(
        WIDTH / 2,
        4,
        _shown(last, table.columns[day_at], currency),
        align="R",
        new_x=XPos.LMARGIN,
        new_y=YPos.NEXT,
    )


# --- Where the figures come from ----------------------------------------------


def _sources(pdf: _Pdf, document: Document) -> None:
    pdf.ln(7)
    pdf.keep_together(45)
    pdf.look(15, bold=True, color=ACCENT)
    pdf.start_section("Where these figures come from")
    pdf.line_of("Where these figures come from", 8)
    for section in document.sections:
        origins = [
            *((figure.label, figure.provenance) for figure in section.figures),
            *((table.title, table.origin) for table in section.tables if table.origin),
        ]
        if not origins:
            continue
        pdf.ln(3)
        pdf.keep_together(25)
        pdf.look(11, bold=True)
        pdf.line_of(section.title, 6)
        # Figures that were worked out from the same rows say so once.
        by_rows: dict[str, dict[str, list[str]]] = {}
        for name, origin in origins:
            meanings = by_rows.setdefault(_rows_of(origin, document.currency), {})
            meanings.setdefault(origin.definition, []).append(name)
        for rows, meanings in by_rows.items():
            pdf.ln(1)
            for meaning, names in meanings.items():
                pdf.look(9)
                pdf.line_of(f"{', '.join(names)}: {meaning}", 4.6)
            pdf.look(9, color=SOFT)
            pdf.line_of(rows, 4.6)


def _rows_of(origin: Provenance, currency: str) -> str:
    def count(number: int) -> str:
        return amounts.written(number, "count", currency)

    parts = []
    if origin.period:
        parts.append(f"{amounts.between(origin.period.start, origin.period.end)}.")
    parts.append(f"From {count(origin.records_used)} {origin.record_name}.")
    if origin.excluded:
        left_out = "; ".join(f"{item.reason}: {count(item.count)}" for item in origin.excluded)
        parts.append(f"Left out: {left_out}.")
    if origin.uploads:
        files = "; ".join(f"{file.filename}, import {file.version}" for file in origin.uploads)
        parts.append(f"Files: {files}.")
    return " ".join(parts)
