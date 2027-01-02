"""Letters and signs that a file lost, or that were garbled, when it was saved."""

import io
import zipfile

import pytest

from app.imports.parsing import CellError, parse_number
from app.imports.reader import FileProblem, open_book, read_table
from tests.unit.test_doubts import BASE, line, reasons, run
from tests.unit.test_reader import excel

# --- A currency sign that became a question mark -----------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("? 120.50", "120.50"),
        ("?1,20,799.59", "120799.59"),
        ("-? 5.00", "-5.00"),
        ("?-5.00", "-5.00"),
        ("(? 5.00)", "-5.00"),
    ],
)
def test_the_usual_csv_of_excel_has_no_rupee_sign(raw, expected):
    assert str(parse_number(raw, ".", "INR")) == expected


@pytest.mark.parametrize("currency", ["USD", "EUR", "GBP"])
def test_a_lost_sign_is_never_one_that_the_file_could_have_kept(currency):
    """These have a sign in that CSV. So what was lost is the sign of another currency."""
    with pytest.raises(CellError, match="sign of the currency was lost"):
        parse_number("? 120.50", ".", currency)


@pytest.mark.parametrize("raw", ["?", "??", "?? 120", "1?20", "? abc", "120 ?"])
def test_other_question_marks_are_no_amounts(raw):
    with pytest.raises(CellError, match="not a number"):
        parse_number(raw, ".", "INR")


def test_the_preview_says_that_the_sign_was_lost():
    checked = run(f"{BASE},Amount", "1,2026-05-13,A,2,? 90.50", "2,2026-05-13,A,1,? 50.00")
    assert (line(checked)["amount"], reasons(checked)) == (90.5, [])
    assert checked.notes == [
        "The sign of the currency was lost when this file was saved: Amount says “? 90.50”. "
        "2 such amounts are read as INR."
    ]


# --- Letters that became question marks ----------------------------------------------


def test_names_that_lost_their_letters_are_pointed_out():
    """Two names of the same length are then the same name."""
    checked = run(f"{BASE},Amount", "1,2026-05-13,???? ???,2,90", "2,2026-05-13,?ukasz,1,50")
    assert len(checked.notes) == 1
    assert "2 cells of SKU" in checked.notes[0]
    assert "“???? ???”" in checked.notes[0]
    assert "CSV UTF-8" in checked.notes[0]


@pytest.mark.parametrize("name", ["Who?", "What? Me", "Tea?", "?"])
def test_a_question_is_no_lost_letter(name):
    assert run(f"{BASE},Amount", f"1,2026-05-13,{name},2,90").notes == []


# --- UTF-8 that was read as Windows text and saved again ------------------------------


def garbled(text: str) -> str:
    """What Excel shows when it opens UTF-8 without its mark."""
    return "".join(bytes([byte]).decode("cp1252", "ignore") or chr(byte) for byte in text.encode())


NAMES = ["Éva Nagy", "राम कुमार", "ఆశ", "Łukasz", "東京の店", "₹ 1,250.00", "“Gold” – 5 €"]


@pytest.mark.parametrize("name", NAMES)
def test_garbled_text_is_put_right(name):
    assert garbled(name) != name
    table = read_table("a.csv", f'Name,City\n"{garbled(name)}",x\n'.encode("utf-8-sig"))
    assert next(table.rows)[1][0] == name
    assert table.garbled == (garbled(name), name)


def test_the_preview_shows_the_place_that_was_put_right():
    name = "A very long name of a product with a dash – and more words behind it"
    checked = run(f"{BASE},Amount", f"1,2026-05-13,{garbled(name)},2,90")
    assert checked.notes == [
        "The letters in this file were garbled when it was saved before. “…with a dash â€“ and "
        "more words behind it” is read as “…with a dash – and more words behind it”."
    ]


def test_garbled_text_in_a_workbook_is_put_right():
    content = excel(("A", [["Größe", "Preis"], [garbled("Größe L"), 5]]))
    table = read_table("a.xlsx", content)
    assert next(table.rows)[1] == ["Größe L", 5]


def test_garbled_column_names_are_put_right():
    assert read_table("a.csv", f"{garbled('Größe')},B\n1,2\n".encode()).headers == ["Größe", "B"]


@pytest.mark.parametrize(
    "name", ["SÃO PAULO", "José", "MÜNCHEN", "Â", "Ã", "naïve", "5 °C", "Ação", "£5", "«Å»"]
)
def test_text_that_is_right_stays_as_it_is(name):
    table = read_table("a.csv", f"Name,City\n{name},x\n".encode())
    assert next(table.rows)[1][0] == name
    assert table.garbled is None


# --- Other formats of Excel ---------------------------------------------------------


def archive(**parts: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as made:
        for name, text in parts.items():
            made.writestr(name.replace("__", "/").replace("_dot_", "."), text)
    return buffer.getvalue()


STRICT = '<workbook xmlns="http://purl.oclc.org/ooxml/spreadsheetml/main"><sheets/></workbook>'


@pytest.mark.parametrize(
    ("name", "content", "message"),
    [
        ("a.xlsb", archive(xl__workbook_dot_bin="x"), r"binary workbook \(.xlsb\)"),
        (
            "a.ods",
            archive(mimetype="application/vnd.oasis.opendocument.spreadsheet"),
            "LibreOffice",
        ),
        ("a.xlsx", archive(xl__workbook_dot_xml=STRICT), "Strict Open XML"),
        ("a.docx", archive(word__document_dot_xml="x"), "no Excel file"),
    ],
)
def test_other_kinds_of_files_are_named(name, content, message):
    with pytest.raises(FileProblem, match=message):
        open_book(name, content)
