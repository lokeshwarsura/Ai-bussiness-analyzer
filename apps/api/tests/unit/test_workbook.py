"""An uploaded file is not trusted. A few KB can unpack to more than the server's memory."""

import io
import zipfile

import pytest
from openpyxl import Workbook

from app.core.config import get_settings
from app.imports import workbook
from app.imports.reader import FileProblem, open_book, read_table

STRINGS = (
    '<Override PartName="/xl/other.xml" ContentType="application/vnd.openxmlformats-'
    'officedocument.spreadsheetml.sharedStrings+xml"/></Types>'
)


def book(changes: dict[str, tuple[str, str]] | None = None, **parts: str) -> bytes:
    """A small file of two rows, with changes in its parts and with further parts."""
    made = Workbook()
    made.active.append(["Order ID", "Date", "Quantity"])
    made.active.append(["A1", "2026-01-05", 2])
    made.save(saved := io.BytesIO())
    out = io.BytesIO()
    with (
        zipfile.ZipFile(saved) as old,
        zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as new,
    ):
        for name in old.namelist():
            text = old.read(name).decode()
            for part, (find, instead) in (changes or {}).items():
                if name.endswith(part):
                    assert find in text
                    text = text.replace(find, instead, 1)
            new.writestr(name, text)
        for name, text in parts.items():
            new.writestr(f"xl/{name}.xml", text)
    return out.getvalue()


def rows(content: bytes) -> list:
    return list(read_table("sales.xlsx", content).rows)


def sheet(find: str, instead: str) -> bytes:
    return book({"sheet1.xml": (find, instead)})


END = "</row></sheetData>"


@pytest.fixture
def small(monkeypatch):
    """Lower limits, so that the files here can stay small."""
    monkeypatch.setattr(get_settings(), "max_upload_rows", 100)
    monkeypatch.setattr(workbook, "PART_TAGS", 2_000)


def test_a_usual_file():
    assert rows(book()) == [(2, ["A1", "2026-01-05", 2])]


def test_a_row_with_endless_cells():
    file = sheet(END, "<c/>" * 300_000 + END)
    assert len(file) < 10_000
    with pytest.raises(FileProblem, match="a row that is too long"):
        rows(file)


def test_a_cell_with_endless_text():
    text = "a" * (workbook.ROW_BYTES + 2 * workbook.CHUNK)
    cell = f'<c t="inlineStr"><is><t>{text}</t></is></c>'
    with pytest.raises(FileProblem, match="a row that is too long"):
        rows(sheet(END, cell + END))


def test_a_row_number_far_down(small):
    with pytest.raises(FileProblem, match="more than 500 rows"):
        rows(sheet(END, '</row><row r="999999999"><c><v>1</v></c>' + END))


def test_endless_empty_rows(small):
    with pytest.raises(FileProblem, match="more than 500 rows"):
        rows(sheet(END, "</row>" + '<row ht="15"/>' * 2_000 + "<row>" + END))


def test_a_large_sheet_that_does_not_say_its_size(small):
    row = "<row>" + '<c t="n"><v>7</v></c>' * 20 + "</row>"
    file = book(
        {
            "sheet1.xml": ('<dimension ref="A1:C2" />', ""),
            "/sheet1.xml": (END, f"</row>{row * 400}</sheetData>"),
        }
    )
    assert rows(file)[-1] == (402, [7] * 20)


def test_an_endless_table_of_texts(small):
    """Under another name than usual, because the file itself says which part it is."""
    table = '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">{}</sst>'
    types = {"[Content_Types].xml": ("</Types>", STRINGS)}
    assert rows(book(types, other=table.format("<si><t>TEA</t></si>" * 900)))
    with pytest.raises(FileProblem, match="too large once opened"):
        open_book("sales.xlsx", book(types, other=table.format("<si/>" * 5_000)))


def test_endless_styles(small):
    file = book({"styles.xml": ("</cellXfs>", "<xf/>" * 3_000 + "</cellXfs>")})
    with pytest.raises(FileProblem, match="too large once opened"):
        open_book("sales.xlsx", file)


def test_what_comes_after_the_rows_is_not_read():
    links = "".join(f'<hyperlink ref="A{n}" location="B{n}"/>' for n in range(200_000))
    file = sheet("</sheetData>", f"</sheetData><hyperlinks>{links}</hyperlinks>")
    assert rows(file) == [(2, ["A1", "2026-01-05", 2])]


@pytest.mark.parametrize(
    "file",
    [
        pytest.param(lambda: sheet(END, "<c></row></sheetData>"), id="not closed"),
        pytest.param(lambda: sheet(END, '</row><row r="x">' + END), id="wrong row number"),
        pytest.param(
            lambda: sheet("<worksheet", "<!DOCTYPE a [<!ENTITY b 'c'>]><worksheet"), id="entity"
        ),
        pytest.param(lambda: book({"workbook.xml": ("</workbook>", "")}), id="workbook"),
        pytest.param(lambda: book({"[Content_Types].xml": ("</Types>", "")}), id="types"),
    ],
)
def test_a_damaged_file(file):
    with pytest.raises(FileProblem, match=r"could not be opened|is damaged"):
        rows(file())


def test_a_csv_row_with_endless_cells():
    with pytest.raises(FileProblem, match="Row 2 of this CSV is too long"):
        list(read_table("sales.csv", b"Order ID,Date\n" + b"," * 2_000_000 + b"\nA1,B").rows)
