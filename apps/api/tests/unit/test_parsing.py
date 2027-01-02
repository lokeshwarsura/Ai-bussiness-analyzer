from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.imports.parsing import (
    CellError,
    as_body,
    as_ref,
    as_text,
    mixed_units,
    parse_date,
    parse_number,
    parse_quantity,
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
        ("(-5)", ".", "-5"),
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


# --- As other systems write them ------------------------------------------------


@pytest.mark.parametrize(
    "raw",
    [
        "13 April 2026",
        "13th April 2026",
        "April 13th, 2026",
        "13Apr2026",
        "13-APR-26",
        "Apr-13-26",
        "13 Apr '26",
        "Mon, 13 Apr 2026",
        "Monday, April 13, 2026",
        "13/04/2026, 10:20",
        "13/04/2026 10.20",
        "13.04.2026.",
        "13. 04. 2026",
        "13 / 04 / 2026",
        "'13/04/2026",
        '="13/04/2026"',
        "\u200b13/04/2026\ufeff",
        "20260413",
        20260413,
        "2026年4月13日",
        "11:38 PM, April 13 2026",
        "11:38 PM April 13, 2026",
        "Mon Apr 13 10:20:11 2026",
        "13. Apr. 2026",
        # Months in other languages, with and without their accents.
        "13 avril 2026",
        "13 abr. 2026",
        "13. Apr 2026",
        "13 अप्रैल 2026",
    ],
)
def test_one_day_in_many_forms(raw):
    assert parse_date(raw, "dmy", KOLKATA, TODAY) == date(2026, 4, 13)


@pytest.mark.parametrize(
    ("raw", "month"),
    [("13 Sept 2025", 9), ("13 août 2025", 8), ("13 dic 2025", 12), ("13. Mai 2025", 5)],
)
def test_months_of_other_languages(raw, month):
    assert parse_date(raw, "dmy", KOLKATA, TODAY) == date(2025, month, 13)


@pytest.mark.parametrize(
    ("raw", "day"),
    [
        # 20:00 in London is already the next day in Kolkata.
        ("2026-04-13 20:00:00 UTC", 14),
        ("2026-04-13T20:00:00Z", 14),
        ("2026-04-13 20:00:00+00", 14),
        ("2026-04-13 20:00:00 +0000 UTC", 14),
        ("Mon, 13 Apr 2026 20:00:00 +0000", 14),
        ("Mon, 13 Apr 2026 20:00:00 GMT", 14),
        ("Mon Apr 13 2026 20:00:00 GMT+0530 (India Standard Time)", 13),
        ("Apr 13, 2026 11:30:00 AM PDT", 14),
        # Three countries call their time IST, so the day stays as it is written.
        ("2026-04-13 20:00:00 IST", 13),
        ("2026-04-13 20:00:00", 13),
    ],
)
def test_the_day_where_the_company_is(raw, day):
    assert parse_date(raw, "dmy", KOLKATA, TODAY) == date(2026, 4, day)


@pytest.mark.parametrize(
    "raw",
    [
        *("10:20:11", "10.20", "April 2026", "Monday", "13 Foo 2026", "20261399", "99999999"),
        *("31 April 2026", "2026-04-13 25:99", 2026, 413, "INV-20260413", "1 2 3 2026"),
    ],
)
def test_what_is_no_day_is_refused(raw):
    with pytest.raises(CellError):
        parse_date(raw, "dmy", KOLKATA, TODAY)


def test_the_order_of_day_and_month_is_found_beside_a_time():
    assert settle_date_format(["4/13/2026, 10:20 PM"], TODAY)[0] == "mdy"
    assert settle_date_format(["13 / 4 / 2026"], TODAY)[0] == "dmy"


@pytest.mark.parametrize(
    ("raw", "currency", "expected"),
    [
        ("1,200/-", "INR", "1200"),
        ("Rs. 1,200/-", "INR", "1200"),
        ("50.00-", "INR", "-50.00"),
        ("+12", "INR", "12"),
        ("12.", "INR", "12"),
        ("50.00/Nos", "INR", "50.00"),
        ("50.00 per kg", "INR", "50.00"),
        ("US$12", "USD", "12"),
        ("A$12.50", "AUD", "12.50"),
        ("R$ 12", "BRL", "12"),
        ("₩1200", "KRW", "1200"),
        ("12 kr", "SEK", "12"),
        ("12 zł", "PLN", "12"),
        ("₺12", "TRY", "12"),
        ("R120.00", "ZAR", "120.00"),
        ("１２", "JPY", "12"),
        ("१२", "INR", "12"),
        ("\u200b12\ufeff", "INR", "12"),
        ('="12"', "INR", "12"),
        ("'12", "INR", "12"),
    ],
)
def test_numbers_as_other_systems_write_them(raw, currency, expected):
    assert parse_number(raw, ".", currency) == Decimal(expected)


@pytest.mark.parametrize("raw", ["nil", "N.A.", "—", "None", "#N/A", "\u200b"])
def test_other_words_for_nothing(raw):
    assert parse_number(raw, ".", "INR") is None


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("#REF!", "formula"),
        ("#DIV/0!", "formula"),
        ("US$12", "but the upload is set to INR"),
        ("12 kr", "but the upload is set to INR"),
        ("12 boxes", "not a number"),
        ("12-13", "not a number"),
        ("--12", "not a number"),
    ],
)
def test_numbers_that_say_something_else_are_refused(raw, message):
    with pytest.raises(CellError, match=message):
        parse_number(raw, ".", "INR")


@pytest.mark.parametrize(
    ("raw", "expected"), [("2 Nos", "2"), ("10 pcs", "10"), ("2.5 kg", "2.5"), ("3 Units", "3")]
)
def test_a_quantity_can_have_its_unit(raw, expected):
    assert parse_quantity(raw, ".") == Decimal(expected)


def test_a_quantity_with_money_or_words_is_refused():
    for raw in ("2 apples", "2 kg 3", "kg"):
        with pytest.raises(CellError):
            parse_quantity(raw, ".")


def test_two_sizes_of_one_measure_do_not_add_up():
    assert mixed_units(["500 g", "2 kg"]) == ("g", "kg")
    assert mixed_units(["500 ml", "2 Ltr", "3"]) == ("l", "ml")
    assert mixed_units(["2 kg", "5 Nos", "3 KGS", "7"]) is None


@pytest.mark.parametrize(
    "raw",
    [
        *("NULL", "null", "None", "nan", "NaN", "N/A", "NA", "n.a.", "nil", "-", "--", "—"),
        *("#N/A", "#REF!", "#VALUE!", "\u200b", "'", '=""'),
    ],
)
def test_a_word_for_nothing_is_no_id(raw):
    """Otherwise all rows without a customer would be one good customer."""
    assert as_ref(raw) is None


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ('="0012"', "0012"),
        ("'0012", "0012"),
        ("\u200bC-12\ufeff", "C-12"),
        ("C\u00ad12", "C12"),
        ("０012", "0012"),
        ("None-such", "None-such"),
        ("NAN-1", "NAN-1"),
    ],
)
def test_an_id_is_the_same_however_it_was_exported(raw, expected):
    assert as_ref(raw) == expected


def test_words_for_nothing_in_a_text():
    """NA can be North America, and a review can say "none"."""
    assert as_text("NULL") is None
    assert as_text("#N/A") is None
    assert as_text("-") is None
    assert as_text("NA") == "NA"
    assert as_body("None") == "None"


def test_vowel_signs_and_joiners_stay_in_a_text():
    assert as_text("क्\u200dष") == "क्\u200dष"
