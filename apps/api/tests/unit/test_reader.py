import io
from datetime import datetime, time

import pytest
from openpyxl import Workbook

from app.imports.datasets import CUSTOMERS, SALES, suggest_mapping
from app.imports.reader import FileProblem, open_book, read_table
from app.imports.recognise import look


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


# --- Where the headings are -----------------------------------------------------


def heading(*rows: str, name: str = "a.csv") -> int:
    return read_table(name, "\n".join(rows).encode()).heading_row


def test_headings_below_a_title():
    rows = ["Harbour Traders", "Sales Register", "", "Date;No;Amount", "3-Apr-2026;1;5,50"]
    table = read_table("a.csv", "\n".join(rows).encode())
    assert (table.heading_row, table.headers) == (4, ["Date", "No", "Amount"])
    assert list(table.rows) == [(5, ["3-Apr-2026", "1", "5,50"])]


def test_a_tidy_file_starts_with_its_headings():
    assert heading("A,B,C", "x,y,z", "u,v,w") == 1
    assert heading("Store,2024,2025", "North,1,2") == 1
    assert heading("A", "x") == 1


def test_a_short_table_of_settings_above_the_headings():
    top = ["From,1 Apr 2026,,,,", "To,30 Apr 2026,,,,"]
    assert heading(*top, "Date,No,Item,Qty,Rate,Amount", "3-Apr-2026,1,Chai,2,50,100") == 3


def test_a_year_or_an_empty_word_can_be_a_heading():
    rows = ["A,Soap,x", "B,Brush,y", "C,Comb,z"]
    assert heading("Product ID,Name,2024", *rows) == 1
    assert heading("Product ID,Name,NA", *rows) == 1
    assert heading("Name,2024", "Soap,x", "Brush,y") == 1


def test_a_row_with_too_many_cells_is_not_the_heading():
    broken = "B,bad, slow, late, rude, never again,1"
    assert heading("Product ID,Review text,Rating", "A,good,5", broken, "C,fine,4") == 1
    assert heading("Product ID,Review text,Rating", broken) == 1


def test_a_heading_far_down_can_be_chosen_again():
    notes = [f"Note {number}" for number in range(1, 31)]
    table = read_table("a.csv", "\n".join([*notes, "A,B,C,D,E", *["1,2,3,4,5"] * 4]).encode())
    assert table.heading_row == 31
    assert 31 in [row for row, _ in table.top_rows]


def test_a_cell_that_holds_a_time_does_not_stop_the_upload():
    rows = [["Order ID", "Date", "SKU", "Qty", "Amount", "Cancelled on"]]
    content = excel(("Orders", rows + [["1", datetime(2026, 4, 3), "A", 1, 5, time(0, 0)]] * 2))
    assert look(open_book("a.xlsx", content)).dataset == "sales"


def test_the_person_can_choose_the_heading_row():
    content = b"A,B\nC,D\n1,2\n"
    table = read_table("a.csv", content, heading_row=2)
    assert (table.headers, list(table.rows)) == (["C", "D"], [(3, ["1", "2"])])
    with pytest.raises(FileProblem, match="Row 9 "):
        read_table("a.csv", content, heading_row=9)


def test_the_first_rows_are_kept_to_choose_from():
    table = read_table("a.csv", b"Title\n\nA,B\n1,2\n")
    assert table.top_rows == [(1, "Title"), (3, "A, B"), (4, "1, 2")]


def test_a_cover_sheet_is_passed_over():
    content = excel(
        ("Notes", [["Read me"], ["Made in April"]]),
        ("Orders", [["Order ID", "Date", "SKU", "Qty", "Amount"], ["1", "2026-04-03", "A", 1, 5]]),
        ("Empty", []),
    )
    found = look(open_book("a.xlsx", content))
    assert (found.table.sheet, found.dataset) == ("Orders", "sales")


# --- Quotation marks that are never closed --------------------------------------


@pytest.mark.parametrize(
    ("rows", "where"),
    [
        # To the end of the file
        (['A1,"Mug,2', "A2,Plate,3", "A3,Bowl,4"], 2),
        # Until the next quotation mark, far below
        (["A1,Mug,2", 'A2,"Plate,3', "A3,Bowl,4", 'A4,"Cup, large",5', "A5,Jug,6"], 3),
        # In the last row, where nothing follows
        (["A1,Mug,2", 'A2,"Plate,3'], 3),
    ],
)
def test_an_open_quotation_mark_does_not_swallow_rows(rows, where):
    content = "\n".join(["Order,Product,Quantity", *rows, ""]).encode()
    with pytest.raises(FileProblem, match=rf"row {where} .*never closed"):
        list(read_table("a.csv", content).rows)


def test_an_open_quotation_mark_in_a_long_file():
    rows = ["Order,Product,Quantity", 'A1,"Mug,2', *(f"A{n},Plate,3" for n in range(20_000))]
    with pytest.raises(FileProblem, match=r"row 2 .*never closed"):
        list(read_table("a.csv", "\n".join(rows).encode()).rows)


@pytest.mark.parametrize(
    ("cell", "value"),
    [
        ('5" pipe', '5" pipe'),
        ('"5"" pipe"', '5" pipe'),
        ('"5" pipe', "5 pipe"),
        ('"12 High Street\n\nLeeds"', "12 High Street\n\nLeeds"),
        ('"She said ""wow""\nand left"', 'She said "wow"\nand left'),
    ],
)
def test_other_quotation_marks_are_read_as_before(cell, value):
    content = f"Order,Product,Quantity\nA1,{cell},2\nA2,Plate,3\n".encode()
    assert list(read_table("a.csv", content).rows) == [
        (2, ["A1", value, "2"]),
        (3, ["A2", "Plate", "3"]),
    ]


# --- Files that are not what their name says -------------------------------------


@pytest.mark.parametrize("name", ["a.csv", "a.xls", "a.txt"])
@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"<!DOCTYPE html>\n<html><table><tr><td>Order</td></tr></table></html>", "web page"),
        (b"\xef\xbb\xbf  <table><tr><td>Order</td></tr></table>", "web page"),
        (b'<?xml version="1.0"?>\n<Workbook><Worksheet/></Workbook>', "web page or XML"),
        (b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\n", "PDF"),
    ],
)
def test_a_page_or_a_pdf_with_the_name_of_a_table(name, content, message):
    with pytest.raises(FileProblem, match=message):
        read_table(name, content)


def test_text_with_the_name_of_an_old_excel_file():
    table = read_table("export.xls", b"Order\tProduct\tQuantity\nA1\tMug\t2\n")
    assert table.headers == ["Order", "Product", "Quantity"]
    assert list(table.rows) == [(2, ["A1", "Mug", "2"])]


# --- Other ways to write a table as text -----------------------------------------


def test_whole_rows_in_quotation_marks():
    content = b'"Order,Product,Quantity"\n"A1,""Mug, large"",2"\n"A2,Plate,3"\n'
    table = read_table("a.csv", content)
    assert table.headers == ["Order", "Product", "Quantity"]
    assert list(table.rows) == [(2, ["A1", "Mug, large", "2"]), (3, ["A2", "Plate", "3"])]


def test_one_column_in_quotation_marks_stays_one_column():
    table = read_table("a.csv", b'"Product"\n"Mug"\n"Plate"\n')
    assert (table.headers, list(table.rows)) == (["Product"], [(2, ["Mug"]), (3, ["Plate"])])


@pytest.mark.parametrize("mark", ["~", "^"])
def test_rare_marks_between_the_columns(mark):
    table = read_table("a.txt", mark.join(["Order", "Qty\nA1", "2\n"]).encode())
    assert (table.headers, list(table.rows)) == (["Order", "Qty"], [(2, ["A1", "2"])])


@pytest.mark.parametrize("encoding", ["utf-16-le", "utf-16-be"])
def test_utf_16_without_a_mark_at_its_start(encoding):
    table = read_table("a.csv", "Order,City\nA1,Málaga\nA2,हैदराबाद\n".encode(encoding))
    assert table.headers == ["Order", "City"]
    assert list(table.rows) == [(2, ["A1", "Málaga"]), (3, ["A2", "हैदराबाद"])]


@pytest.mark.parametrize(
    ("encoding", "text"),
    [
        ("cp1251", "Заказ;Товар;Количество\n1;Кружка;2\n"),
        ("cp1253", "Παραγγελία;Προϊόν;Ποσότητα\n1;Κούπα;2\n"),
        ("gbk", "订单编号;产品名称;数量\n1;陶瓷杯子;2\n"),
    ],
)
def test_letters_of_an_unknown_alphabet_are_not_guessed(encoding, text):
    with pytest.raises(FileProblem, match=r"letters .* cannot be read"):
        read_table("a.csv", text.encode(encoding))


def test_letters_of_western_languages_are_still_read():
    text = "Commande;Ville;Note\n1;Besançon;créée à Noël\n2;Þýðing;ÄÖÜ äöü ß\n3;Ørsted;£££ 10–20\n"
    table = read_table("a.csv", text.encode("cp1252"))
    assert next(table.rows)[1] == ["1", "Besançon", "créée à Noël"]


# --- A file without column names --------------------------------------------------


def test_a_first_row_that_looks_like_data_is_pointed_out():
    table = read_table("a.csv", b"1001,2026-01-03,Mug,2,500\n1002,2026-01-04,Plate,1,300\n")
    assert table.heading_row == 1
    assert "Row 1" in table.doubt and "not imported" in table.doubt


@pytest.mark.parametrize(
    "first", ["Order,Date,Product,Quantity,Amount", "Product,2023,2024,2025,2026"]
)
def test_proper_column_names_raise_no_doubt(first):
    table = read_table("a.csv", f"{first}\n1001,2026-01-03,Mug,2,500\n".encode())
    assert table.doubt is None
