"""Opens an Excel file without trusting it.

An .xlsx file is a zip of XML parts. A few KB can unpack to hundreds of MB, and
each XML element takes up to 300 bytes of memory. So everything is counted while
it is unpacked, and reading stops long before the server runs out of memory.
"""

import io
import re
import zipfile
from collections.abc import Iterator
from typing import Any, Self
from xml.etree.ElementTree import ParseError

from openpyxl.reader.excel import ExcelReader
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.workbook import Workbook
from openpyxl.worksheet._read_only import ReadOnlyWorksheet

from app.core.config import get_settings

CHUNK = 64 * 1024
# Elements are counted by their "<", of which each has at least one.
PART_TAGS = 150_000
"""In a part that is read at once, such as the styles."""
TEXT_TAGS = 40
"""In the table of texts, for each row that a file may have."""
ROW_TAGS = 100_000
ROW_BYTES = 16 * 1024 * 1024
UNZIPPED_BYTES = 2 * 1024
"""In the whole file, for each row that a file may have."""
SHEET_ROWS = 5
"""How many times as many rows as a file may have. Empty ones are not data."""
_END_OF_ROWS = re.compile(rb"</(\w+:)?sheetData\s*>")

TOO_LARGE = "This Excel file is too large once opened. Upload it as CSV."
DAMAGED = "This Excel file could not be opened. Save it as .xlsx again."


class FileProblem(ValueError):
    """The file as a whole cannot be used. The message is shown to the user."""


class _TooMuch(Exception):
    """The message is for the user."""


class _NoMoreRows(Exception):
    """What follows the rows of a sheet is not needed."""


class _Part:
    """One part of the file, which counts what is read from it."""

    def __init__(self, source: Any, most_tags: int, problem: str = TOO_LARGE) -> None:
        self.source, self.most_tags, self.problem = source, most_tags, problem
        self.tags = 0

    def read(self, size: int = -1) -> bytes:
        if size < 0:
            return b"".join(iter(lambda: self.read(CHUNK), b""))
        data = self.source.read(size)
        self.tags += data.count(b"<")
        if self.tags > self.most_tags:
            raise _TooMuch(self.problem)
        return data

    def close(self) -> None:
        self.source.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()


class _Rows(_Part):
    """The rows of a sheet. The counts start again at each row."""

    def __init__(self, source: Any) -> None:
        super().__init__(source, ROW_TAGS, "This sheet has a row that is too long.")
        self.bytes, self.tail, self.ended = 0, b"", False

    def next_row(self) -> None:
        self.tags = self.bytes = 0

    def read(self, size: int = -1) -> bytes:
        # The parser asks for more when it has handed out every row it knows.
        if self.ended:
            raise _NoMoreRows
        data = super().read(size)
        self.bytes += len(data)
        if self.bytes > ROW_BYTES:
            raise _TooMuch(self.problem)
        self.ended = bool(_END_OF_ROWS.search(self.tail + data))
        self.tail = data[-64:]
        return data


class _Archive(zipfile.ZipFile):
    most_tags = 0

    def open(self, name: Any, *_: Any, **__: Any) -> Any:
        return _Part(super().open(name), self.most_tags)

    def rows(self, name: str) -> _Rows:
        return _Rows(super().open(name))


class _Sheet(ReadOnlyWorksheet):
    def _get_size(self) -> None:
        """Not read. Some files do not say it, and then the whole sheet is searched for it."""
        self.reset_dimensions()


class _Reader(ExcelReader):
    def __init__(self, content: bytes, most_rows: int) -> None:
        super().__init__(io.BytesIO(content), read_only=True, data_only=True, keep_links=False)
        self.archive = _Archive(io.BytesIO(content))
        self.archive.most_tags = PART_TAGS
        self.most_rows = most_rows

    def read_strings(self) -> None:
        self.archive.most_tags = TEXT_TAGS * self.most_rows
        super().read_strings()
        self.archive.most_tags = PART_TAGS

    def read_worksheets(self) -> None:
        """Without links, pictures and charts, because only the cells are used."""
        for found, part in self.parser.find_sheets():
            if part.target in self.valid_files and "chartsheet" not in part.Type:
                sheet: Any = _Sheet(self.wb, found.name, part.target, self.shared_strings)
                sheet.sheet_state = found.state
                self.wb._sheets.append(sheet)


def open_workbook(content: bytes) -> Workbook:
    most_rows = get_settings().max_upload_rows
    try:
        reader = _Reader(content, most_rows)
        unzipped = sum(item.file_size for item in reader.archive.infolist())
        if unzipped > UNZIPPED_BYTES * most_rows:
            raise _TooMuch(TOO_LARGE)
        reader.read()
    except _TooMuch as problem:
        raise FileProblem(str(problem)) from None
    except (
        InvalidFileException,
        zipfile.BadZipFile,
        ParseError,
        AttributeError,
        KeyError,
        TypeError,
        ValueError,
        OSError,
    ) as problem:
        # The reader does not check a file first, so a damaged one fails anywhere in it.
        raise FileProblem(DAMAGED) from problem
    return reader.wb


def sheet_rows(workbook: Workbook, title: str) -> Iterator[tuple[int, list[Any]]]:
    sheet: Any = workbook[title]
    part = workbook._archive.rows(sheet._worksheet_path)
    sheet._get_source = lambda: part
    most = SHEET_ROWS * get_settings().max_upload_rows
    try:
        for number, cells in enumerate(sheet.iter_rows(values_only=True), start=1):
            if number > most:
                raise _TooMuch(
                    f"This sheet has more than {most:,} rows. "
                    "Delete the empty rows below your data."
                )
            part.next_row()
            yield number, list(cells)
    except _NoMoreRows:
        return
    except _TooMuch as problem:
        raise FileProblem(str(problem)) from None
    except (ParseError, zipfile.BadZipFile, KeyError, TypeError, ValueError) as problem:
        raise FileProblem("This sheet is damaged. Save the file as .xlsx again.") from problem
