"""Rows that are fine and were refused, or that counted although they should not."""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.core.models import Customer, CustomerOrder, OrderLine
from app.imports.datasets import CUSTOMERS, SALES, suggest_mapping
from app.imports.reader import read_table
from app.imports.validate import Options, check
from tests.unit.test_doubts import BASE, fields, line, reasons, run

OPTIONS = Options({}, "INR", ZoneInfo("Asia/Kolkata"), date(2026, 12, 31))

# --- Returns and discounts -------------------------------------------------------


def test_a_discount_with_a_minus_sign_is_the_same_discount():
    checked = run(f"{BASE},Discount,Amount", "1,2026-05-13,A,2,-10,90", "2,2026-05-13,A,1,0,50")
    assert line(checked)["discount"] == Decimal(10)


def test_a_discount_below_zero_beside_others_above_it_is_refused():
    """One of the two signs is then a mistake, or a surcharge."""
    checked = run(f"{BASE},Discount,Amount", "1,2026-05-13,A,2,-10,90", "2,2026-05-13,A,1,5,50")
    assert reasons(checked) == [("Discount", "This cannot be negative")]


def test_a_discount_given_back_has_the_sign_of_the_return():
    checked = run(f"{BASE},Discount,Amount", "1,2026-05-13,A,-1,-10,-90", "2,2026-05-13,A,1,10,90")
    assert [found["discount"] for found in checked.records[OrderLine]] == [10, 10]


def test_a_return_can_have_every_value_below_zero():
    checked = run(f"{BASE},Rate,Amount,Unit cost", "1,2026-05-13,A,-2,-50,-100,-30")
    assert line(checked)["amount"] == -100
    assert line(checked)["unit_cost"] == 30


def test_a_return_without_an_amount_takes_the_price_as_it_is_meant():
    assert line(run(f"{BASE},Rate", "1,2026-05-13,A,-2,-50"))["amount"] == -100


def test_a_price_below_zero_is_still_refused_when_something_was_sold():
    checked = run(f"{BASE},Rate", "1,2026-05-13,A,2,-50")
    assert reasons(checked) == [("Rate", "This cannot be negative")]


# --- Units -----------------------------------------------------------------------


def test_a_quantity_with_its_unit():
    checked = run(f"{BASE},Rate", "1,2026-05-13,A,2 Nos,50.00/Nos", "1,2026-05-13,B,1.5 kg,10/kg")
    assert [found["amount"] for found in checked.records[OrderLine]] == [100, 15]


def test_grams_and_kilograms_in_one_column_do_not_add_up():
    checked = run(f"{BASE},Amount", "1,2026-05-13,A,500 g,5", "2,2026-05-13,A,2 kg,20")
    reason = "This column has both g and kg. Give all quantities in one of them"
    assert reasons(checked) == [("Qty", reason)] * 2


# --- IDs -------------------------------------------------------------------------


def test_ids_that_another_program_turned_into_numbers():
    """A column with an empty cell comes out of pandas as 17850.0, and the same
    customer is 17850 in the customer list."""
    checked = run(f"{BASE},Amount,Customer ID", "1,2026-05-13,A,1,5,17850.0", "2,2026-05-13,A,1,5,")
    found = [order["customer_ref"] for order in checked.records[CustomerOrder]]
    assert found == ["17850", None]


def test_an_id_with_a_real_point_stays():
    checked = run(f"{BASE},Amount,Customer ID", "1,2026-05-13,A,1,5,1.0", "2,2026-05-13,A,1,5,1.5")
    assert [order["customer_ref"] for order in checked.records[CustomerOrder]] == ["1.0", "1.5"]


def test_rows_without_a_customer_are_not_one_customer():
    checked = run(f"{BASE},Amount,Customer ID", "1,2026-05-13,A,1,5,NULL", "2,2026-05-13,A,1,5,nan")
    assert {order["customer_ref"] for order in checked.records[CustomerOrder]} == {None}


# --- An order number on the first line only -----------------------------------------

MERGED = ("7,2026-05-13,A,1,5", ",,B,1,6", "8,2026-05-14,A,1,7", ",,C,1,8")


def test_an_empty_order_number_is_a_question():
    checked = run(f"{BASE},Amount", *MERGED)
    assert fields(checked) == ["blank_is"]
    assert checked.questions[0]["prompt"] == (
        "In 2 of 4 rows, Order ID is empty. Row 3 is the first. What does that mean?"
    )


def test_lines_below_belong_to_the_order_above_when_the_person_says_so():
    checked = run(f"{BASE},Amount", *MERGED, blank_is="above")
    assert not checked.errors
    assert [found["order_ref"] for found in checked.records[OrderLine]] == ["7", "7", "8", "8"]
    assert [order["order_date"].day for order in checked.records[CustomerOrder]] == [13, 14]


def test_or_they_are_refused():
    checked = run(f"{BASE},Amount", *MERGED, blank_is="missing")
    assert ("Order ID", "This is empty") in reasons(checked)
    assert len(checked.records[OrderLine]) == 2


def test_a_sum_without_a_product_does_not_join_the_order_above():
    checked = run(f"{BASE},Amount", *MERGED, ",,,4,26", blank_is="above")
    assert {error.row_number for error in checked.errors} == {6}


def test_a_few_rows_without_a_number_are_refused_as_before():
    rows = [f"{number},2026-05-13,A,1,5" for number in range(40)]
    checked = run(f"{BASE},Amount", *rows, ",2026-05-13,A,1,5")
    assert reasons(checked) == [("Order ID", "This is empty")]


def test_the_date_of_an_order_is_needed_once():
    checked = run(f"{BASE},Amount", "7,2026-05-13,A,1,5", "7,,B,1,6")
    assert not checked.errors
    assert len(checked.records[OrderLine]) == 2


def test_a_day_that_stands_once_above_its_sales():
    head, rows = "Date,SKU,Qty,Amount", ("2026-05-13,A,1,5", ",B,1,6", ",C,1,7")
    assert fields(run(head, *rows, row_is="sale")) == ["blank_is"]
    checked = run(head, *rows, row_is="sale", blank_is="above")
    assert {order["order_date"].day for order in checked.records[CustomerOrder]} == {13}


# --- Rows that are no entries -------------------------------------------------------


def test_headings_that_are_repeated_on_each_page():
    checked = run(f"{BASE},Amount", "1,2026-05-13,A,1,5", f"{BASE},Amount", "2,2026-05-13,A,1,5")
    assert reasons(checked) == [(None, "This row repeats the headings")]


def test_repeated_headings_are_no_customer():
    table = read_table("a.csv", b"Customer ID,Region\nC1,North\nCustomer ID,Region\nC2,South\n")
    mapping = suggest_mapping(CUSTOMERS, table.headers)
    checked = check(CUSTOMERS, table, replace(OPTIONS, mapping=mapping))
    assert [found["customer_ref"] for found in checked.records[Customer]] == ["C1", "C2"]
    assert checked.rejected_count == 1


# --- A column that says what does not count -----------------------------------------


@pytest.mark.parametrize(
    ("heading", "word"),
    [
        ("Event Type", "Return"),
        ("Transaction Type", "Credit Note"),
        ("Void?", "TRUE"),
        ("Cancelled", "Yes"),
        ("Return Status", "Refunded"),
    ],
)
def test_a_return_that_counts_as_a_sale_is_named(heading, word):
    """The person left the column out, or the first rows had no such word."""
    content = f"{BASE},Amount,{heading}\n1,2026-05-13,A,1,5,x\n2,2026-05-13,A,1,7,{word}"
    checked = check(
        SALES,
        read_table("a.csv", content.encode()),
        replace(OPTIONS, mapping=suggest_mapping(SALES, [*BASE.split(","), "Amount"])),
    )
    assert checked.notes == [
        f"In 1 row, {heading} says “{word}”, and the row counts as a sale. If it should not, "
        f"choose {heading} as the Order status."
    ]


def test_a_return_that_is_taken_off_already_is_not_named():
    checked = run(
        f"{BASE},Amount,Event Type", "1,2026-05-13,A,1,5,x", "2,2026-05-13,A,-1,-7,Return"
    )
    assert checked.notes == []


def test_a_column_that_is_the_status_is_not_named():
    checked = run(
        f"{BASE},Amount,Event Type",
        *("1,2026-05-13,A,1,5,Sale", "2,2026-05-13,A,1,7,Return"),
        mapping={"status": "Event Type"},
        statuses={"Sale": True, "Return": False},
    )
    assert checked.notes == []
