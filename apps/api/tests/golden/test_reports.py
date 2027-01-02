"""Report figures equal screen figures.

The demo company has every kind of data. Each value that the API gives to a
screen is looked up in the workbook, where it must be exactly the same, and in
the PDF, where it must be written as the screen writes it.
"""

import io
from datetime import date, datetime
from decimal import Decimal
from itertools import islice

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.jobs import run_all
from app.reports import amounts
from app.reports.document import DEMO
from app.reports.pdf import ROWS

PERIOD = {"preset": "last_12_months"}

# sheet: where the screen gets it, the list, the name, and {heading: value}.
TABLES = {
    "Revenue over time": (
        "metrics/over-time",
        "buckets",
        "start",
        {"To": "end", "Revenue (INR)": "revenue", "Orders": "orders"},
    ),
    **{
        title: (
            f"metrics/breakdown/{dimension}",
            "groups",
            "name",
            {
                "Revenue (INR)": "revenue",
                "On the period before": "change",
                "Share of revenue": "share",
                "Orders": "orders",
                "Quantity": "quantity",
                "Gross profit (INR)": "gross_profit",
                "Gross margin": "gross_margin",
            },
        )
        for title, dimension in (
            ("Performance", "product"),
            ("Categories", "category"),
            ("Regions", "region"),
            ("Sales channels", "channel"),
        )
    },
    "Bought together": (
        "analyses/pairs",
        "pairs",
        "first_name",
        {
            "Orders with both": "together",
            "Expected by chance": "by_chance",
            "Of orders with the first": "share_of_first",
            "Of orders with the second": "share_of_second",
        },
    ),
    "Segments": (
        "customers/segments",
        "segments",
        "key",
        {
            "Customers": "customers",
            "Share of customers": "share",
            "Revenue (INR)": "revenue",
            "Share of revenue": "revenue_share",
        },
    ),
    "Away longer than usual": (
        "customers/lapsing",
        "customers",
        "customer_id",
        {"Why": "why", "Last purchase": "last_purchase", "Purchases": "purchases"},
    ),
    "Who may cancel next": (
        "analyses/churn-risk",
        "customers",
        "customer_id",
        {"Estimated chance": "chance"},
    ),
    "Reviews by product": (
        "analyses/reviews",
        "products",
        "name",
        {"Reviews": "reviews", "Unhappy": "unhappy", "Share unhappy": "unhappy_share"},
    ),
    "By channel": (
        "metrics/marketing/channels",
        "channels",
        "channel",
        {
            "Spend (INR)": "spend",
            "Share of spend": "share",
            "Clicks": "clicks",
            "Attributed revenue (INR)": "attributed_revenue",
            "Return": "return_on_ad_spend",
        },
    ),
}
KINDS = {
    "revenue": "money",
    "gross_profit": "money",
    "spend": "money",
    "attributed_revenue": "money",
    "share": "ratio",
    "gross_margin": "ratio",
    "revenue_share": "ratio",
    "unhappy_share": "ratio",
    "chance": "whole_ratio",
    "share_of_first": "whole_ratio",
    "share_of_second": "whole_ratio",
    "return_on_ad_spend": "multiple",
}


def same(cell, value) -> bool:
    if value is None:
        return cell in ("Not available", "Not known")
    if isinstance(cell, datetime):
        return cell.date() == date.fromisoformat(value)
    if isinstance(cell, int | float):
        return Decimal(str(cell)) == Decimal(value)
    return cell == value


def rows_of(sheet) -> list[dict]:
    """The rows under the heading, which is the line that is kept in view."""
    top = sheet[sheet.freeze_panes].row - 1
    lines = islice(sheet.iter_rows(values_only=True), top - 1, None)
    header = next(lines)
    return [dict(zip(header, line, strict=True)) for line in lines]


@pytest.fixture
def report(asha):
    company = asha.send("POST", "/demo-company", 201)["id"]
    run_all()
    path = f"/organisations/{company}"
    made = asha.send("POST", f"{path}/reports", 201, json=PERIOD)
    run_all()
    files = {
        form: asha.get(f"{path}/reports/{made['id']}/file/{form}").content
        for form in ("xlsx", "pdf")
    }
    pages = [
        " ".join(page.extract_text().split()) for page in PdfReader(io.BytesIO(files["pdf"])).pages
    ]
    # Marketing ends on another day. A report has one period for everything.
    dates = {"preset": "custom", **made["period"]}
    return (
        lambda screen, **more: asha.get(f"{path}/{screen}", **{**dates, **more}),
        load_workbook(io.BytesIO(files["xlsx"])),
        pages,
    )


def test_report_figures_equal_screen_figures(report):
    screen, workbook, pages = report
    pdf = " ".join(pages)

    # Every figure with its comparisons.
    figures = {(row["Section"], row["Figure"]): row for row in rows_of(workbook["Figures"])}
    seen = 0
    for section, path in (
        ("Sales", "metrics/summary"),
        ("Customers", "customers/summary"),
        ("Subscriptions", "customers/churn"),
        ("Marketing", "metrics/marketing/summary"),
    ):
        for figure in screen(path)["figures"]:
            row = figures.pop((section, figure["label"]))
            assert same(row["Value"], figure["value"]), figure
            before = {item["basis"]: item for item in figure["comparisons"]}
            for basis, heading in (
                ("previous_period", "Period before"),
                ("last_year", "Last year"),
            ):
                value = before.get(basis, {}).get("value")
                assert (row[heading] is None) if value is None else same(row[heading], value)
            shown = amounts.written(
                Decimal(figure["value"]), figure["unit"], figure["currency"] or "INR"
            )
            assert f"{figure['label']} {shown}" in pdf, figure["label"]
            seen += 1
    assert figures == {}
    assert seen == 15

    # Every row of every table, and in the PDF the first ones.
    for title, (path, key, name, values) in TABLES.items():
        found = screen(
            path, **({} if "over-time" in path or "segments" in path else {"limit": 100})
        )
        items, rows = found[key], rows_of(workbook[title])
        assert len(items) > 1, title
        assert len(rows) >= len(items), title
        for number, (item, row) in enumerate(zip(items, rows, strict=False)):
            first = next(iter(row.values()))
            if name not in ("key", "name", "first_name"):
                assert same(first, item[name]), (title, first)
            elif name != "key":
                assert first == (item[name] or item.get("key") or item.get("product")), title
            for heading, field in values.items():
                assert same(row[heading], item[field]), (title, heading, row, item)
                if number < ROWS and field in KINDS and title != "Revenue over time":
                    value = item[field]
                    shown = (
                        "Not available"
                        if value is None
                        else amounts.written(Decimal(value), KINDS[field], "INR")
                    )
                    assert shown in pdf, (title, heading, shown)

    # A forecast is shown with three digits, in the report too.
    forecast = screen("analyses/forecast")
    total, *weeks = rows_of(workbook["Expected revenue"])
    assert len(weeks) == len(forecast["weeks"]) > 1
    for row, item in zip([total, *weeks], [forecast["total"], *forecast["weeks"]], strict=True):
        for heading, field in (
            ("Expected", "expected"),
            ("Likely from", "low"),
            ("Likely to", "high"),
        ):
            value = Decimal(item[field])
            assert Decimal(str(row[f"{heading} (INR)"])) == amounts.estimate(value)
            assert amounts.written(value, "estimate", "INR") in pdf

    # Each figure behind a suggestion has its source as well.
    origins = [row for row in rows_of(workbook["Sources"]) if row["Section"] == "Suggestions"]
    evidence = [figure for item in screen("actions")["actions"] for figure in item["evidence"]]
    assert len(evidence) > 3
    for row, figure in zip(origins, evidence, strict=True):
        assert row["Figure or table"].startswith(figure["label"])
        assert row["What it means"] == figure["provenance"]["definition"]
        assert row["Rows used"] == figure["provenance"]["records_used"]
    # Suggestions are the ones on their screen, with the same evidence.
    suggestions = rows_of(workbook["What is worth doing"])
    assert [row["Suggestion"] for row in suggestions] == [
        item["title"] for item in screen("actions")["actions"]
    ]
    for row, item in zip(suggestions, screen("actions")["actions"], strict=True):
        for figure in item["evidence"]:
            shown = amounts.written(
                Decimal(figure["value"]), figure["unit"], figure["currency"] or "INR"
            )
            assert f"{figure['label']}: {shown}" in row["Because"]

    # Rule 8: demo data is labelled on every page and every sheet.
    assert all(DEMO in page for page in pages)
    for sheet in workbook:
        assert sheet["A2"].value == DEMO, sheet.title
