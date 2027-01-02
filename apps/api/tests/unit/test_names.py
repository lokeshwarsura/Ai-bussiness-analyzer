import pytest

from app.imports.names import (
    about_purchases,
    currency_in,
    name_within,
    names_a_vendor,
    same_name,
    words,
)
from app.imports.translations import HEADINGS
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
        ("ஆர்டர் எண்", ("ஆர்டர்", "எண்")),
        ("Größe", ("größe",)),
        ("Customer's State", ("customer", "state")),
        ("Nº", ("number",)),
        ("Order IDs", ("order", "ids")),
        # Other languages, with and without their accents.
        ("Bestell-Nr.", ("order", "number")),
        ("Numéro de facture", ("invoice", "number")),
        ("NUMERO DE FACTURA", ("invoice", "number")),
        ("बिल नंबर", ("invoice", "number")),
        ("注文番号", ("order", "number")),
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


def test_a_heading_in_another_language_has_one_meaning():
    """Each one is listed once, and is no English name of something else."""
    headings = [heading for group in HEADINGS.values() for heading in group]
    assert len(set(headings)) == len(headings)
    for name, group in HEADINGS.items():
        assert words(name) == tuple(name.split())
        assert {words(heading) for heading in group} == {words(name)}


@pytest.mark.parametrize(
    ("header", "name"),
    [
        ("Oder Date", "orderdate"),
        ("Prodcut", "product"),
        ("Catagory", "category"),
        ("Quanity", "quantity"),
        ("Ammount", "amount"),
        ("Costumer ID", "customerid"),
        ("Order Date & Time", "orderdate"),
        ("Order Timestamp", "orderdate"),
        ("Qty (Nos)", "quantity"),
        ("Amount in Rs.", "amount"),
        ("Amount (incl. GST)", "amount"),
        ("Created (UTC)", "created"),
        # These are words of their own, or something else.
        ("Produce", "produce"),
        ("States", "states"),
        ("Orders", "orders"),
        ("Amount (refunded)", ""),
        ("Amount (GST)", ""),
        ("Date (2)", ""),
    ],
)
def test_the_name_without_what_is_around_it(header, name):
    assert name_within(header)[0] == name


def test_several_things_are_named_like_one_but_a_single_word_can_be_a_count():
    assert name_within("Order IDs")[1] == "orderid"
    assert name_within("Product Names")[1] == "productname"
    assert name_within("Quantities")[1] == "*quantity"
    assert name_within("Orders")[1] == "*order"
    assert name_within("Status")[1] == "status"


def test_who_supplies_is_about_purchases_and_a_price_for_suppliers_is_not():
    assert about_purchases("Supplier")
    assert about_purchases("Supplier Name")
    assert about_purchases("Lieferant")
    assert not about_purchases("Supplier Discounted Price")
    assert names_a_vendor("Vendor Name")
    assert names_a_vendor("Vendor")
    assert not names_a_vendor("Vendor Price")
