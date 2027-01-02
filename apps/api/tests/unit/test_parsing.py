from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.imports.parsing import (
    CellError,
    as_ref,
    as_text,
    parse_date,
    parse_number,
    settle_date_format,
    settle_decimal_mark,
)

TODAY = date(2026, 6, 15)
KOLKATA = ZoneInfo("Asia/Kolkata")


@pytest.mark.parametrize(
    ("raw", "mark", "expected"),
    [
        ("1234.50", ".", "1234.50"),
        ("1,234.50", ".", "1234.50"),
        ("1,23,456.78", ".", "123456.78"),  # Indian grouping
        ("1.234,50", ",", "1234.50"),
        ("1 234,50", ",", "1234.50"),
        ("1\u00a0234,50", ",", "1234.50"),
        ("₹ 1,200", ".", "1200"),
        ("INR 99", ".", "99"),
        ("99INR", ".", "99"),
        ("Rs. 450", ".", "450"),
        ("-5", ".", "-5"),
        ("\u22125", ".", "-5"),
        ("(5.00)", ".", "-5.00"),
        ("-₹5", ".", "-5"),
        (".5", ".", "0.5"),
        (0.1 + 0.2, ".", "0.3"),
        (957.5775, ".", "957.5775"),
        (12, ".", "12"),
    ],
)
def test_numbers_are_read_exactly(raw, mark, expected):
    assert parse_number(raw, mark, "INR") == Decimal(expected)


@pytest.mark.parametrize("raw", ["", "  ", None, "n/a", "-", "NULL"])
def test_empty_numbers_are_missing_not_zero(raw):
    assert parse_number(raw, ".", "INR") is None


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("abc", "not a number"),
        ("1,23.4", "not a number"),
        ("1,234,56", "not a number"),
        ("12%", "percentage"),
        ("1.2E+05", "shortened"),
        ("$5", "set to INR"),
        ("USD 5", "set to INR"),
        ("€5", "set to INR"),
        (True, "not a number"),
        (float("nan"), "not a number"),
        ("9" * 20, "too large"),
    ],
)
def test_unclear_numbers_are_refused(raw, message):
    with pytest.raises(CellError, match=message):
        parse_number(raw, ".", "INR")


@pytest.mark.parametrize(
    ("raw", "date_format", "expected"),
    [
        ("2026-04-03", "dmy", date(2026, 4, 3)),
        ("2026/04/03", "mdy", date(2026, 4, 3)),
        ("03/04/2026", "dmy", date(2026, 4, 3)),
        ("03/04/2026", "mdy", date(2026, 3, 4)),
        ("3-4-26", "dmy", date(2026, 4, 3)),
        ("3 Apr 2026", "mdy", date(2026, 4, 3)),
        ("Apr 3, 2026", "dmy", date(2026, 4, 3)),
        ("03/04/2026 14:33", "dmy", date(2026, 4, 3)),
        ("03/04/2026 2:33 PM", "dmy", date(2026, 4, 3)),
        ("2026-04-03T20:00:00Z", "dmy", date(2026, 4, 4)),  # already the 4th in Kolkata
        ("2026-04-03T10:00:00+05:30", "dmy", date(2026, 4, 3)),
        (datetime(2026, 4, 3, 9, 30), "mdy", date(2026, 4, 3)),
        ("15/03/99", "dmy", date(1999, 3, 15)),
    ],
)
def test_dates(raw, date_format, expected):
    assert parse_date(raw, date_format, KOLKATA, TODAY) == expected


@pytest.mark.parametrize("raw", ["31/02/2026", "13/13/2026", "hello", 45291, "1/2/3", "2026-13-01"])
def test_impossible_dates_are_refused(raw):
    with pytest.raises(CellError):
        parse_date(raw, "dmy", KOLKATA, TODAY)


def test_date_order_is_taken_from_proof_in_the_file():
    assert settle_date_format(["03/04/2026", "25/04/2026"], TODAY) == ("dmy", None)
    assert settle_date_format(["03/04/2026", "04/25/2026"], TODAY) == ("mdy", None)
    assert settle_date_format(["2026-04-03"], TODAY) == ("dmy", None)
    assert settle_date_format(["04/04/2026"], TODAY) == ("dmy", None)


def test_ambiguous_dates_ask():
    found, question = settle_date_format(["03/04/2026", "05/06/2026"], TODAY)
    assert found is None
    assert [option["label"] for option in question["options"]] == [
        "3 April 2026 (day first)",
        "4 March 2026 (month first)",
    ]


def test_contradicting_dates_ask():
    found, question = settle_date_format(["25/04/2026", "04/25/2026"], TODAY)
    assert found is None and question


def test_decimal_mark_is_taken_from_proof_in_the_file():
    assert settle_decimal_mark(["1,234", "12.50"], "INR") == (".", None)
    assert settle_decimal_mark(["1.234", "12,50"], "EUR") == (",", None)
    assert settle_decimal_mark(["12", "15"], "INR") == (".", None)


def test_ambiguous_thousands_ask():
    found, question = settle_decimal_mark(["1,234"], "INR")
    assert found is None
    assert "1,234" in question["prompt"]


def test_ids_keep_their_identity():
    assert as_ref(1001.0) == "1001"
    assert as_ref(1001) == "1001"
    assert as_ref("00123") == "00123"
    assert as_ref(" A  1 ") == "A 1"
    with pytest.raises(CellError, match="shortened"):
        as_ref("1.23457E+11")


def test_na_is_a_real_value_in_text():
    assert as_text("NA") == "NA"  # North America
