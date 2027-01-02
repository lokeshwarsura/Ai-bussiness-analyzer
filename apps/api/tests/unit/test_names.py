import pytest

from app.imports.names import currency_in, same_name, words
from app.imports.values import fits, multiply


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("InvoiceNo", ("invoice", "number")),
        ("customerID", ("customer", "id")),
        ("Bill No.", ("bill", "number")),
        ("Order #", ("order", "number")),
        ("Order Dt", ("order", "date")),
        ("Total Price (INR)", ("total", "price")),
        ("Amount in ₹", ("amount",)),
        ("Amount (Rs.)", ("amount",)),
        ("Amount INR", ("amount",)),
        ("Date of order", ("date", "order")),
        ("amazon-order-id", ("amazon", "order", "id")),
        ("MONTHLY_CHARGES", ("monthly", "charges")),
        ("HTMLBody", ("html", "body")),
        # Letters of other scripts stay whole, with their vowel signs.
        ("ऑर्डर संख्या", ("ऑर्डर", "संख्या")),
        ("Größe", ("größe",)),
        ("", ()),
        ("₹", ()),
    ],
)
def test_words(header, expected):
    assert words(header) == expected


@pytest.mark.parametrize(
    ("header", "name", "same"),
    [
        ("Date of order", "order date", True),
        ("price per unit", "Price Per Unit", True),
        ("Value per conversion", "conversion value", False),
        ("Sales per order", "sales order", False),
        ("Order sales", "sales order", False),
        ("Clicks (all)", "clicks", False),
    ],
)
def test_same_name(header, name, same):
    assert same_name(header, name) is same


def test_a_word_that_is_also_a_currency_code_stays():
    assert words("TOTAL ALL") == ("total", "all")
    assert words("Clicks (all)") == words("Clicks (ALL)") == ("clicks", "all")
    assert words("Size (cup)") == ("size", "cup")
    assert words("Top") == ("top",)


@pytest.mark.parametrize(
    ("header", "code"),
    [
        ("Price (USD)", "USD"),
        ("price (usd)", "USD"),
        ("Price (TRY)", "TRY"),
        ("Sales (All)", None),
        ("Clicks (ALL)", None),
        ("How to (try)", None),
        ("Amount INR", "INR"),
        ("Amount (₹)", "INR"),
        ("Amount ($)", None),  # several countries use it
        ("Amount", None),
        ("TOTAL ALL", None),
    ],
)
def test_the_currency_in_a_heading(header, code):
    assert currency_in(header) == code


def test_a_column_with_a_few_bad_cells_is_still_suggested():
    assert fits("money", ["100", "n/a", "₹1,200.50", "ask Ravi"])
    assert fits("date", ["2026-05-13", "13/5/2026", "tomorrow"])
    assert not fits("date", ["Monday", "Tuesday", "2026-05-13"])
    assert fits("date", [None, ""])


def test_a_total_that_is_the_product_of_two_columns():
    assert multiply([("2", "50", "100"), ("3", "33.33", "100"), (None, "1", "1")])
    assert not multiply([("2", "50", "118"), ("3", "20", "60")])
    assert not multiply([])
