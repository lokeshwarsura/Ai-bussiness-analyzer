"""The two files that are written from one document."""

import io
import re
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.metrics.figure import Comparison, Exclusion, Figure, PeriodOut, Provenance, SourceUpload
from app.reports import pdf, workbook
from app.reports.document import DEMO, Column, Document, Section, Table

MARCH = PeriodOut(start=date(2026, 3, 1), end=date(2026, 3, 31))
FEBRUARY = PeriodOut(start=date(2026, 1, 29), end=date(2026, 2, 28))
YEAR_AGO = PeriodOut(start=date(2025, 3, 1), end=date(2025, 3, 31))
ORIGIN = Provenance(
    definition="Sum of line amounts, after discounts.",
    period=MARCH,
    records_used=1234,
    record_name="order lines",
    excluded=[Exclusion(reason="Rows skipped when these files were imported", count=7)],
    uploads=[
        SourceUpload(
            id="8a5cc1cf-3b1a-4b3c-9d57-2b8a5f9f1d11", filename="=march sales.csv", version=3
        )
    ],
    calculated_at=datetime(2026, 4, 1, 9, 30, tzinfo=UTC),
)
REVENUE = Figure(
    key="revenue",
    label="Revenue",
    unit="money",
    currency="INR",
    value=Decimal("1234567.895"),
    provenance=ORIGIN,
    comparisons=[
        Comparison(
            basis="previous_period",
            period=FEBRUARY,
            value=Decimal("1000000"),
            change=Decimal("0.234568"),
        ),
        Comparison(basis="last_year", period=YEAR_AGO, reason="Your data starts on 1 Jan 2026."),
    ],
)
MARGIN = Figure(
    key="gross_margin",
    label="Gross margin",
    unit="ratio",
    currency=None,
    value=Decimal("0.4"),
    coverage=Decimal("0.85"),
    provenance=ORIGIN,
    comparisons=[
        Comparison(
            basis="previous_period",
            period=FEBRUARY,
            value=Decimal("0.35"),
            change=Decimal("0.05"),
            change_unit="points",
        ),
    ],
)
ORDERS = Figure(
    key="orders",
    label="Repeat rate",
    unit="ratio",
    currency=None,
    value=None,
    reason="Your sales files have no customer column.",
    provenance=ORIGIN,
)


def document(*names: str, rows=None, demo=False, currency="INR", **changes) -> Document:
    table = Table(
        title="Performance",
        columns=[
            Column("Product"),
            Column("Product ID", only_in_workbook=True),
            Column("Revenue", "money"),
            Column("Share", "ratio"),
            Column("Sold on", "date"),
        ],
        rows=rows
        or [
            (name, f"P{number}", Decimal("1234567.895"), Decimal("0.123456"), date(2026, 3, 4))
            for number, name in enumerate(names or ["Tea"], 1)
        ],
        total=changes.pop("total", len(rows or names or ["Tea"])),
        origin=ORIGIN,
    )
    missing = Table(title="Regions", reason="Your sales files have no region column.")
    return Document(
        **{
            "company": "Asha's Shop",
            "currency": currency,
            "is_demo": demo,
            "start": date(2026, 3, 1),
            "end": date(2026, 3, 31),
            "made_at": datetime(2026, 4, 1, 15, 0, tzinfo=UTC),
            "timezone": "Asia/Kolkata",
            "sections": [Section("Sales", [REVENUE, MARGIN, ORDERS], [table, missing])],
            **changes,
        }
    )


def sheets(content: Document):
    return load_workbook(io.BytesIO(workbook.write(content)))


def text(content: Document) -> list[str]:
    pages = PdfReader(io.BytesIO(pdf.write(content))).pages
    return [" ".join(page.extract_text().split()) for page in pages]


def cells(sheet) -> list:
    return [cell for row in sheet.iter_rows() for cell in row if cell.value is not None]


def table_row(sheet, first) -> list:
    return next([cell for cell in row] for row in sheet.iter_rows() if row[0].value == first)


# --- Workbook -----------------------------------------------------------------


def test_the_workbook_has_exact_numbers_that_can_be_added():
    name, reference, revenue, share, sold = table_row(sheets(document())["Performance"], "Tea")
    assert (name.value, reference.value) == ("Tea", "P1")
    assert (revenue.value, revenue.data_type, revenue.number_format) == (
        1234567.895,
        "n",
        "#,##0.00",
    )
    assert (share.value, share.number_format) == (0.123456, "0.0%")
    assert sold.value.date() == date(2026, 3, 4)


def test_figures_have_their_changes_and_reasons():
    sheet = sheets(document())["Figures"]
    header = [cell.value for cell in table_row(sheet, "Section")]
    rows = {
        row[1].value: dict(zip(header, (cell.value for cell in row), strict=True))
        for row in sheet.iter_rows()
    }
    revenue, margin, repeat = rows["Revenue"], rows["Gross margin"], rows["Repeat rate"]
    assert (revenue["Value"], revenue["Unit"]) == (1234567.895, "INR")
    assert (revenue["Period before"], revenue["Change"]) == (1000000, 0.234568)
    assert (revenue["Last year"], revenue["Change on last year"]) == (None, None)
    assert (margin["Value"], margin["Change"]) == (0.4, 5)
    assert margin["Covers"] == 0.85
    assert repeat["Value"] == "Not available"
    assert repeat["Note"] == "Your sales files have no customer column."


@pytest.mark.parametrize("name", ['=HYPERLINK("http://x","y")', "+1", "-1", "@a", "\t=1", "\r=1"])
def test_text_never_runs_as_a_formula(name):
    book = sheets(document(name))
    for sheet in book:
        for cell in cells(sheet):
            assert cell.data_type != "f", cell.value
            if cell.data_type == "s" and str(cell.value)[:1] in "=+-@\t\r":
                assert cell.quotePrefix
    assert name.strip() in [cell.value for cell in cells(book["Performance"])]


def test_control_characters_do_not_break_either_file():
    content = document("Te\x00a\x0b\x1f \ud800 cup\nsaucer")
    names = [cell.value for cell in cells(sheets(content)["Performance"])]
    assert "Tea cup saucer" in names
    assert "Tea cup saucer" in " ".join(text(content))


def test_numbers_that_a_spreadsheet_would_round_stay_exact():
    exact = Decimal("90071992547409931.25")
    row = ("Tea", "P1", exact, Decimal("0.5"), date(2026, 3, 4))
    cell = table_row(sheets(document(rows=[row]))["Performance"], "Tea")[2]
    assert (cell.value, cell.data_type) == ("90071992547409931.25", "s")


def test_the_number_format_follows_the_currency():
    formats = {
        currency: table_row(sheets(document(currency=currency))["Performance"], "Tea")[2]
        for currency in ("JPY", "KWD")
    }
    assert formats["JPY"].number_format == "#,##0"
    assert formats["KWD"].number_format == "#,##0.000"


def test_whole_numbers_have_no_loose_decimal_point():
    """Excel shows the point of a format such as #,##0.### also without decimals."""
    columns = [Column("Product"), Column("Sold", "count"), Column("Expected", "estimate")]
    rows = [("Tea", Decimal("1234"), Decimal("98812")), ("Rice", Decimal("2.5"), Decimal("0.0512"))]
    table = Table(title="Performance", columns=columns, rows=rows, total=2, origin=ORIGIN)
    sheet = sheets(document(sections=[Section("Sales", [], [table])]))["Performance"]
    formats = {
        name: [cell.number_format for cell in table_row(sheet, name)[1:]]
        for name in ("Tea", "Rice")
    }
    assert formats["Tea"] == ["#,##0", "#,##0"]
    assert formats["Rice"] == ["#,##0.0", "#,##0.0000"]
    assert table_row(sheet, "Tea")[2].value == 98800


def test_the_first_sheet_lists_what_is_there_and_what_is_not():
    book = sheets(document())
    assert book.sheetnames == ["About", "Figures", "Performance", "Sources"]
    about = {row[0].value: row[1].value for row in book["About"].iter_rows(max_col=2)}
    assert about["Company"] == "Asha's Shop"
    assert about["Period"] == "1 Mar 2026 to 31 Mar 2026"
    assert about["Amounts in"] == "INR"
    assert about["Regions"] == "Your sales files have no region column."


def test_sources_say_where_each_figure_comes_from():
    sheet = sheets(document())["Sources"]
    header = [cell.value for cell in table_row(sheet, "Section")]
    rows = [[cell.value for cell in row] for row in sheet.iter_rows()]
    source = dict(zip(header, next(row for row in rows if row[1] == "Revenue"), strict=True))
    assert source["What it means"] == "Sum of line amounts, after discounts."
    assert (source["From"].date(), source["To"].date()) == (MARCH.start, MARCH.end)
    assert (source["Rows used"], source["Rows are"]) == (1234, "order lines")
    assert source["Rows left out"] == "Rows skipped when these files were imported: 7"
    assert source["Files"] == "=march sales.csv, import 3"
    assert "Performance" in [row[1] for row in rows]


def test_sheet_names_are_allowed_and_differ():
    long = "Everything that was bought by anybody [at] all/ever"
    twice = [Table(long, [Column("A")], [("x",)], 1, ORIGIN) for _ in range(2)]
    names = sheets(document(sections=[Section("Sales", [], twice)])).sheetnames
    assert len(set(names)) == len(names) == 5
    assert all(len(name) <= 31 for name in names)


# --- PDF ----------------------------------------------------------------------


def test_the_pdf_shows_the_same_values():
    content = " ".join(text(document()))
    for expected in (
        "Asha's Shop",
        "1 Mar 2026 to 31 Mar 2026",
        "₹12,34,567.90",
        "+23.5%",
        "40.0%",
        "+5.0 points",
        "Covers 85.0% of revenue",
        "Not available",
        "Your sales files have no customer column.",
        "Your sales files have no region column.",
        "4 Mar 2026",
        "12.3%",
        "Sum of line amounts, after discounts.",
        "1,234 order lines",
        "Rows skipped when these files were imported: 7",
        "=march sales.csv",
    ):
        assert expected in content, expected


def test_long_tables_are_cut_in_the_pdf_and_say_so():
    names = [f"Product number {number}" for number in range(1, 26)]
    content = " ".join(text(document(*names, total=8000)))
    assert "Product number 10" in content
    assert "Product number 11" not in content
    assert "The first 10 of 8,000. The workbook has more." in content
    note = "The first 25 of 8,000."
    assert note in [cell.value for cell in cells(sheets(document(*names, total=8000))["About"])]


def test_only_the_bars_of_a_chart_are_coloured():
    """A colour that is left on would paint every table after the chart."""
    days = [(date(2026, 3, day), Decimal(day)) for day in (1, 2, 3)]
    columns = [Column("From", "date"), Column("Revenue", "money")]
    chart = Table("Revenue over time", columns, days, 3, ORIGIN, chart=(0, 1))
    sections = [Section("Sales", [], [chart, *document("Tea", "Mug").sections[0].tables])]
    pages = PdfReader(io.BytesIO(pdf.write(document(sections=sections)))).pages
    drawn = "\n".join(page.get_contents().get_data().decode("latin-1") for page in pages)
    assert len(re.findall(r"^\S+ \S+ \S+ \S+ re [fB]", drawn, re.MULTILINE)) == len(days)


def test_a_report_without_dates():
    content = document(start=None, end=None)
    assert "All data" in " ".join(text(content))


def test_demo_data_is_labelled_on_every_page_and_sheet():
    names = [f"Product {number}" for number in range(12)]
    sections = document(*names).sections * 4
    demo = document(demo=True, sections=sections)
    pages = text(demo)
    assert len(pages) > 1
    assert all(DEMO in page for page in pages)
    for sheet in sheets(demo):
        assert DEMO in [cell.value for cell in cells(sheet)], sheet.title
    assert DEMO not in " ".join(text(document()))


def test_names_in_other_alphabets():
    known = "Café Ömer, Чай, Καφές, चाय का कप, ₹ €"
    content = " ".join(text(document(known)))
    assert "Café Ömer, Чай, Καφές" in content
    assert "चाय" in content
    assert "letters that this file cannot show" not in content
    unknown = " ".join(text(document("茶碗")))
    assert "letters that this file cannot show" in unknown


def test_an_earlier_loss_is_shown_although_it_gives_no_percentage():
    loss = Comparison(
        basis="last_year",
        period=YEAR_AGO,
        value=Decimal("-61000"),
        reason="The earlier value is not above zero, so there is no growth rate.",
    )
    profit = REVENUE.model_copy(update={"comparisons": [loss]})
    content = document("Sales")
    content.sections[0].figures[:] = [profit]
    assert "Was -₹61,000.00" in " ".join(" ".join(text(content)).split())


def test_the_workbook_writes_no_sign_for_a_change_that_is_too_small_to_show():
    """Excel was asked: 0.0004 is then shown as 0.0%, and 0.0005 still as +0.1%. The cell
    keeps the exact change."""
    formats = {cell.number_format for cell in cells(sheets(document())["Figures"])}
    assert "[>=0.0005]+0.0%;[<=-0.0005]-0.0%;0.0%" in formats
    assert '[>=0.05]+0.0" points";[<=-0.05]-0.0" points";0.0" points"' in formats
