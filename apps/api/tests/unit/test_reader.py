import io
from datetime import datetime

import pytest
from openpyxl import Workbook

from app.imports.datasets import CUSTOMERS, SALES, suggest_mapping
from app.imports.reader import FileProblem, read_table


def excel(*sheets: tuple[str, list[list]]) -> bytes:
    workbook = Workbook()
    workbook.remove(workbook.active)
    for title, rows in sheets:
        sheet = workbook.create_sheet(title)
        for row in rows:
            sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


@pytest.mark.parametrize(
    "content",
    [
        "Order;Amount\nA1;1.234,50\n".encode("utf-8-sig"),
        b"Order\tAmount\nA1\t1.234,50\n",
        b"Order|Amount\nA1|1.234,50\n",
        "Order;Amount\nA1;1.234,50\n".encode("utf-16"),
    ],
)
def test_other_delimiters_and_encodings(content):
    table = read_table("sales.csv", content)
    assert table.headers == ["Order", "Amount"]
    assert list(table.rows) == [(2, ["A1", "1.234,50"])]


def test_windows_text_is_readable():
    table = read_table("a.csv", "Name,City\nJosé,Málaga\n".encode("cp1252"))
    assert next(table.rows)[1] == ["José", "Málaga"]


def test_row_numbers_match_the_spreadsheet():
    table = read_table("a.csv", b"\nA,B\n1,2\n\n3,4\n")
    assert [number for number, _ in table.rows] == [3, 5]


def test_quoted_commas_and_line_breaks():
    table = read_table("a.csv", b'A,B\n"x, y","two\nlines"\nz,w\n')
    assert list(table.rows) == [(2, ["x, y", "two\nlines"]), (3, ["z", "w"])]


def test_repeated_and_missing_headings_get_names():
    assert read_table("a.csv", b"A,A,,B\n1,2,3,4\n").headers == ["A", "A (2)", "Column 3", "B"]


def test_excel_types_and_sheet_choice():
    content = excel(
        ("Notes", [["Read me"]]),
        ("Data", [["Order", "Date"], [1001, datetime(2026, 4, 3)]]),
    )
    first = read_table("a.xlsx", content)
    assert (first.sheets, first.sheet) == (["Notes", "Data"], "Notes")
    chosen = read_table("a.xlsx", content, "Data")
    assert list(chosen.rows) == [(2, [1001, datetime(2026, 4, 3)])]


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("a.csv", b"", "empty"),
        ("a.csv", b"\n\n", "no rows"),
        ("a.pdf", b"%PDF", "CSV or Excel"),
        ("a.xls", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "old or protected"),
        ("a.xlsx", b"PK\x03\x04broken", "could not be opened"),
        ("a.csv", b"A,B\n\x00\x01,2\n", "not readable"),
    ],
)
def test_unusable_files_are_explained(name, content, message):
    with pytest.raises(FileProblem, match=message):
        list(read_table(name, content).rows)


def test_mapping_suggestions():
    headers = ["Invoice No", "SKU", "Invoice Date", "Qty", "Total", "Customer", "Notes"]
    assert suggest_mapping(SALES, headers) == {
        "order_id": "Invoice No",
        "product": "SKU",
        "order_date": "Invoice Date",
        "quantity": "Qty",
        "amount": "Total",
        "customer_id": "Customer",
    }
    assert suggest_mapping(CUSTOMERS, ["Id", "Id (2)"]) == {"customer_id": "Id"}
