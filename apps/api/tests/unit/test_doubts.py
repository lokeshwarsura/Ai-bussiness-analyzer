"""Columns that can be read two ways: what is asked, and what an answer does."""

from datetime import date
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.core.models import CustomerOrder, OrderLine
from app.imports.datasets import DATASETS, SALES, mapping_problems, suggest_mapping
from app.imports.doubts import Answers, find_misfits, find_warnings
from app.imports.parsing import CellError, as_currency
from app.imports.reader import FileProblem, read_table
from app.imports.validate import Checked, Options, check

BASE = "Order ID,Date,SKU,Qty"


def run(header: str, *rows: str, mapping: dict | None = None, **answers) -> Checked:
    """Each row starts after the date and product, which do not matter here."""
    table = read_table("file.csv", "\n".join([header, *rows]).encode())
    return check(
        SALES,
        table,
        Options(
            mapping={**suggest_mapping(SALES, table.headers), **(mapping or {})},
            currency="INR",
            timezone=ZoneInfo("Asia/Kolkata"),
            today=date(2026, 12, 31),
            answers=Answers(**answers),
        ),
    )


def fields(checked: Checked) -> list[str]:
    return [question["field"] for question in checked.questions]


def labels(checked: Checked) -> list[str]:
    return [option["label"] for option in checked.questions[0]["options"]]


def line(checked: Checked, number: int = 0) -> dict:
    assert not checked.questions, checked.questions
    assert not checked.errors, checked.errors
    return checked.records[OrderLine][number]


def reasons(checked: Checked) -> list[tuple[str | None, str]]:
    assert not checked.questions, checked.questions
    return [(error.column, error.reason) for error in checked.errors]


# --- Currency -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("cell", "code"), [("usd ", "USD"), ("₹", "INR"), ("€", "EUR"), ("", None), (None, None)]
)
def test_currency_codes(cell, code):
    assert as_currency(cell) == code


@pytest.mark.parametrize("cell", ["Rupees", "$", "XYZ", 12])
def test_what_is_not_a_currency_code(cell):
    with pytest.raises(CellError, match="not a currency code"):
        as_currency(cell)


def test_an_order_has_one_currency():
    checked = run(f"{BASE},Amount,Currency", "1,2026-05-13,A,1,5,INR", "1,2026-05-13,B,1,5,USD")
    assert reasons(checked) == [("Currency", "Order 1 has more than one currency: INR and USD")] * 2


def test_a_currency_that_is_only_on_the_first_row_counts_for_the_order():
    checked = run(f"{BASE},Amount,Currency", "1,2026-05-13,A,1,5,USD", "1,2026-05-13,B,1,6,")
    assert len(checked.records[OrderLine]) == 2
    assert [order["currency"] for order in checked.records[CustomerOrder]] == ["USD"]


def test_the_sign_on_an_amount_must_fit_the_currency_of_its_row():
    checked = run(f"{BASE},Amount,Currency", "1,2026-05-13,A,1,$25,USD", "2,2026-05-13,A,1,$25,INR")
    assert reasons(checked) == [("Amount", "This is in $, but the row is in INR")]


def test_foreign_amounts_still_raise_the_question_about_decimals():
    checked = run(f"{BASE},Amount,Currency", '1,2026-05-13,A,1,"USD 1,234",USD')
    assert fields(checked) == ["decimal_mark"]


# --- Amounts ------------------------------------------------------------------


def test_an_amount_is_quantity_times_price():
    assert line(run(f"{BASE},Rate", "1,2026-05-13,A,3,0.1"))["amount"] == Decimal("0.3")


def test_no_digit_is_lost_in_a_long_multiplication():
    found = line(run(f"{BASE},Rate", "1,2026-05-13,A,1.0000000001,123456789012.12345678901234567"))
    assert str(found["amount"]) == "123456789024.469135690224691348901234567"


def test_a_line_amount_wins_over_a_price():
    assert line(run(f"{BASE},Rate,Amount", "1,2026-05-13,A,2,100,190"))["amount"] == 190


def test_one_of_the_two_is_needed():
    problems = mapping_problems(SALES, BASE.split(","), suggest_mapping(SALES, BASE.split(",")))
    assert problems == ["Choose the column for Line amount or Unit price."]
    checked = run(f"{BASE},Rate", "1,2026-05-13,A,2,")
    assert reasons(checked) == [("Rate", "This is empty")]


def test_a_return_without_amounts():
    assert line(run(f"{BASE},Rate", "1,2026-05-13,A,-2,100"))["amount"] == -200
    checked = run(f"{BASE},Rate", "1,2026-05-13,A,-2,-100")
    assert reasons(checked) == [("Rate", "This cannot be negative")]


PRICED = f"{BASE},Rate,Discount"


def test_a_discount_next_to_a_price():
    asked = run(PRICED, "1,2026-05-13,A,2,200,50")
    assert fields(asked) == ["price_is"]
    assert asked.questions[0]["prompt"] == (
        "Order 1 has 2 at a price of 200, with a discount of 50. What did the customer pay?"
    )
    assert labels(asked) == [
        "350. The discount still has to be taken off",
        "400. The discount is already taken off the price",
    ]
    before = line(run(PRICED, "1,2026-05-13,A,2,200,50", price_is="before"))
    after = line(run(PRICED, "1,2026-05-13,A,2,200,50", price_is="after"))
    assert (before["amount"], before["discount"]) == (350, 50)
    assert (after["amount"], after["discount"]) == (400, 50)


def test_a_share_next_to_a_price():
    before = line(run(PRICED, "1,2026-05-13,A,2,200,10%", price_is="before"))
    after = line(run(PRICED, "1,2026-05-13,A,2,180,10%", price_is="after"))
    assert (before["amount"], before["discount"]) == (360, 40)
    assert (after["amount"], after["discount"]) == (360, 40)


def test_a_returned_line_gives_its_discount_back():
    found = line(run(PRICED, "1,2026-05-13,A,-2,200,50", price_is="before"))
    assert (found["amount"], found["discount"]) == (-350, 50)


def test_a_discount_larger_than_the_price():
    checked = run(PRICED, "1,2026-05-13,A,1,20,50", price_is="before")
    assert reasons(checked) == [("Discount", "This is more than the price of the line")]


ORDERS = f"{BASE},Amount"


def test_the_same_amount_on_every_row_of_an_order():
    rows = ["1,2026-05-13,A,1,90", "1,2026-05-13,B,2,90", "2,2026-05-13,A,1,70"]
    assert fields(run(ORDERS, *rows)) == []  # one order can be chance
    rows += ["3,2026-05-13,A,5,40", "3,2026-05-13,B,1,40"]
    assert fields(run(ORDERS, *rows)) == ["amount_is"]
    assert fields(run(ORDERS, *rows, "4,2026-05-13,A,1,10", "4,2026-05-13,B,1,20")) == []
    assert len(run(ORDERS, *rows, amount_is="line").rows) == 5
    with pytest.raises(FileProblem, match="Amount is the amount of a whole order"):
        run(ORDERS, *rows, amount_is="order")


REPEATED = [
    "1,2026-05-13,A,1,90",
    "1,2026-05-13,B,2,90",
    "2,2026-05-13,A,1,70",
    "2,2026-05-13,B,1,70",
]


@pytest.mark.parametrize("odd", [",", "0,0", "n/a,n/a", "abc,abc"])
def test_an_order_without_amounts_does_not_hide_a_repeated_total(odd):
    first, second = odd.split(",")
    rows = [*REPEATED, f"3,2026-05-13,A,1,{first}", f"3,2026-05-13,B,1,{second}"]
    assert fields(run(ORDERS, *rows)) == ["amount_is"]


def test_a_cell_that_cannot_be_read_does_not_hide_a_repeated_total():
    rows = [*REPEATED, "3,2026-05-13,A,1,40", "3,2026-05-13,B,1,oops"]
    assert fields(run(ORDERS, *rows)) == ["amount_is"]


def test_an_order_without_amounts_does_not_hide_a_total_on_the_first_row():
    rows = ["1,2026-05-13,A,1,90", "1,2026-05-13,B,2,", "2,2026-05-13,A,1,", "2,2026-05-13,B,1,"]
    asked = run(ORDERS, *rows)
    assert fields(asked) == ["amount_is"]
    assert asked.questions[0]["prompt"].startswith("Order 1 has 2 rows, and only the first")


# --- Discounts ----------------------------------------------------------------

SOLD = f"{BASE},Amount,Discount"


def test_no_question_about_clear_discounts():
    assert line(run(SOLD, "1,2026-05-13,A,1,90,10"))["discount"] == 10
    assert line(run(SOLD, "1,2026-05-13,A,1,90,0"))["discount"] == 0
    assert line(run(SOLD, "1,2026-05-13,A,1,90,"))["discount"] is None
    assert line(run(SOLD, "1,2026-05-13,A,1,90,10%"))["discount"] == 10


def test_small_discounts_can_be_money():
    assert fields(run(SOLD, "1,2026-05-13,A,1,9,0.5")) == ["discount_is"]
    assert line(run(SOLD, "1,2026-05-13,A,1,9,0.5", discount_is="amount"))["discount"] == Decimal(
        "0.5"
    )


def test_a_column_that_is_called_a_percentage():
    header = f"{BASE},Amount,Discount %"
    asked = run(header, "1,2026-05-13,A,1,80,20")
    assert fields(asked) == ["discount_is"]
    assert labels(asked) == [
        "20 in money, so 100 before the discount",
        "20% off, so 100 before the discount",
    ]
    assert line(run(header, "1,2026-05-13,A,1,400,20", discount_is="percent"))["discount"] == 100


def test_shares_that_make_no_sense():
    checked = run(SOLD, "1,2026-05-13,A,1,0,100%", "2,2026-05-13,A,1,50,120%")
    assert reasons(checked) == [
        ("Discount", "A discount of 100% leaves no amount to work from. Give it as an amount"),
        ("Discount", "A discount cannot be more than 100%"),
    ]


def test_a_free_item_with_a_price():
    found = line(run(PRICED, "1,2026-05-13,A,1,50,100%", price_is="before"))
    assert (found["amount"], found["discount"]) == (0, 50)


# --- Costs --------------------------------------------------------------------


@pytest.mark.parametrize("name", ["Unit cost", "Cost price", "Purchase price"])
def test_no_question_about_a_clear_unit_cost(name):
    assert line(run(f"{BASE},Amount,{name}", "1,2026-05-13,A,3,90,20"))["unit_cost"] == 20


def test_no_question_about_a_cost_when_every_line_has_one_unit():
    found = line(run(f"{BASE},Amount,Cost", "1,2026-05-13,A,1,90,20"))
    assert (found["unit_cost"], found["total_cost"]) == (20, None)


def test_most_sales_at_a_small_loss_are_possible():
    """Two of three lose money, and the goods cost 250 for 200 that was paid."""
    rows = ["1,2026-05-13,A,1,60,80", "2,2026-05-13,A,1,60,80", "3,2026-05-13,A,1,80,90"]
    assert run(f"{BASE},Amount,Unit cost", *rows).questions == []


def test_a_cost_that_cannot_be_true_is_asked_about():
    rows = ["1,2026-05-13,A,1,60,80", "2,2026-05-13,A,3,60,150", "3,2026-05-13,A,1,80,70"]
    header = f"{BASE},Amount,Unit cost"
    [question] = run(header, *rows).questions
    assert question["prompt"] == (
        "In 2 of 3 rows, the goods would have cost more than they were sold for. Order 2 has 3 "
        "units for 60, and Unit cost says 150. What is that?"
    )
    assert labels(run(header, *rows)) == [
        "The cost of one unit, so 450 for the 3. These were sold at a loss",
        "The cost of all 3 together",
        "I am not sure. Leave the costs out, so that no profit is shown",
    ]
    assert line(run(header, *rows, cost_is="unit"), 1)["unit_cost"] == 150
    assert line(run(header, *rows, cost_is="line"), 1)["total_cost"] == 150
    left_out = line(run(header, *rows, cost_is="none"), 1)
    assert (left_out["unit_cost"], left_out["total_cost"]) == (None, None)


def test_the_cost_of_returned_lines():
    rows = ["1,2026-05-13,A,-3,-90,60", "2,2026-05-13,A,-3,-90,-60", "3,2026-05-13,A,3,90,60"]
    checked = run(f"{BASE},Amount,COGS", *rows, cost_is="line")
    assert [line(checked, number)["total_cost"] for number in range(3)] == [-60, -60, 60]
    checked = run(f"{BASE},Amount,COGS", "1,2026-05-13,A,3,90,-60", cost_is="line")
    assert reasons(checked) == [("COGS", "This cannot be negative")]


# --- Status -------------------------------------------------------------------

STATUS = f"{BASE},Amount,Status"


def test_every_status_is_asked_about():
    rows = ["1,2026-05-13,A,1,5,Paid", "1,2026-05-13,B,1,5,", "2,2026-05-13,A,1,5,Void"]
    rows.append("3,2026-05-13,A,1,5,")
    asked = run(STATUS, *rows)
    assert asked.questions[0]["items"] == [
        {"value": "Paid", "label": "Paid (1 order)"},
        {"value": "Void", "label": "Void (1 order)"},
        {"value": "", "label": "No status (1 order)"},
    ]
    # An answer that leaves one out is not an answer to it.
    assert fields(run(STATUS, *rows, statuses={"Paid": True, "": True})) == ["statuses"]
    done = run(STATUS, *rows, statuses={"Paid": True, "Void": False, "": True})
    assert [(row["status"], row["counts"]) for row in done.records[OrderLine]] == [
        ("Paid", True),
        ("Paid", True),
        ("Void", False),
        (None, True),
    ]


def test_one_line_of_an_order_can_be_cancelled():
    rows = ["1,2026-05-13,A,1,5,Shipped", "1,2026-05-13,B,1,7,Cancelled"]
    done = run(STATUS, *rows, statuses={"Shipped": True, "Cancelled": False})
    assert [row["counts"] for row in done.records[OrderLine]] == [True, False]


def test_a_bad_first_row_does_not_take_the_status_with_it():
    rows = ["1,2026-05-13,A,one,5,Void", "1,2026-05-13,B,1,7,"]
    done = run(STATUS, *rows, statuses={"Void": False})
    assert [(row["status"], row["counts"]) for row in done.records[OrderLine]] == [("Void", False)]


def test_a_cancellation_date_counts_for_the_whole_order():
    header = f"{BASE},Amount,Cancelled at"
    done = run(
        header, "1,2026-05-13,A,1,5,2026-05-14", "1,2026-05-13,B,1,7,", "2,2026-05-13,A,1,5,"
    )
    assert [row["counts"] for row in done.records[OrderLine]] == [False, False, True]
    assert [order["cancelled_on"] for order in done.records[CustomerOrder]] == [
        date(2026, 5, 14),
        None,
    ]


def test_a_column_with_many_values_is_not_a_status():
    rows = [f"{number},2026-05-13,A,1,5,note {number}" for number in range(31)]
    with pytest.raises(FileProblem, match="Status has 31 different values"):
        run(STATUS, *rows)


# --- Warnings -----------------------------------------------------------------


def warnings(kind: str, headers: str, currency: str = "INR") -> list[str]:
    dataset, names = DATASETS[kind], headers.split(",")
    mapping = {
        key: header
        for key, header in suggest_mapping(dataset, names).items()
        if key not in ("currency", "status", "cancelled_on")
    }
    return find_warnings(dataset, names, mapping, currency)


def test_a_tidy_file_has_no_warning():
    assert warnings("sales", f"{BASE},Amount,Customer,Region") == []


def test_columns_that_could_matter_are_named():
    found = warnings("sales", f"{BASE},Amount,Currency,Order status,Refunded Amount")
    assert found == [
        "The column Currency is not used. Every amount will be read as INR.",
        "The column Order status is not used. Cancelled orders would count as sales.",
        "The column Refunded Amount is not used. Refunds in it will not be taken off.",
    ]
    assert warnings("marketing", "Date,Channel,Spend,Currency") == [
        "The column Currency is not used. Every amount will be read as INR."
    ]


def test_a_calculated_amount_is_announced():
    assert warnings("sales", f"{BASE},Rate") == [
        "The file has no line amounts, so each is worked out as quantity times unit price."
    ]
    found = warnings("sales", f"{BASE},Rate,Order discount")
    assert found[1:] == [
        "The column Order discount is not used. Discounts in it will not be taken off."
    ]


def test_a_heading_that_names_another_currency():
    assert warnings("sales", f"{BASE},Amount (USD)") == [
        "The column Amount (USD) says USD, but its amounts will be read as INR."
    ]
    assert warnings("sales", f"{BASE},Amount (USD)", "USD") == []


def test_purchases_are_not_sales():
    assert warnings("sales", f"{BASE},Amount,Supplier") == [
        "The column Supplier suggests that this file lists what you bought, not what you sold."
    ]
    assert warnings("sales", f"{BASE},Amount,Vendor") == []  # Shopify's word for a brand


# --- One row for each sale, without order numbers -------------------------------

SALE = "Date,SKU,Qty"


def test_a_question_names_the_sale_when_there_is_no_order_number():
    found = run(f"{SALE},Amount,Discount", "2026-02-03,TEA,12,5200.55,0.09", row_is="sale")
    [question] = found.questions
    assert question["prompt"] == (
        "The sale of TEA on 3 Feb 2026 was for 5,200.55, and Discount says 0.09. What is that?"
    )
    found = run(f"{SALE},Rate,Cost", "2026-02-03,TEA,3,100,180", row_is="sale")
    assert found.questions[0]["prompt"].startswith(
        "The sale of TEA on 3 Feb 2026 has 3 units, and Cost says 180."
    )


def test_a_question_about_a_sale_with_a_date_that_cannot_be_read():
    rows = ("someday,TEA,12,5200.55,0.09", "2026-02-03,CUP,1,20,0.1")
    found = run(f"{SALE},Amount,Discount", *rows, row_is="sale")
    assert found.questions[0]["prompt"].startswith("One sale was for 5,200.55")


def test_a_sale_does_not_take_the_status_of_another():
    rows = ("2026-02-03,TEA,1,100,Cancelled", "2026-02-04,TEA,1,200,")
    answers = {"row_is": "sale", "statuses": {"Cancelled": False, "": True}}
    found = run(f"{SALE},Amount,Order status", *rows, **answers)
    assert [line(found, number)["counts"] for number in (0, 1)] == [False, True]


def test_a_sale_does_not_take_the_currency_of_another():
    rows = ("2026-02-03,TEA,1,100,USD", "2026-02-04,TEA,1,200,")
    found = run(f"{SALE},Amount,Currency", *rows, row_is="sale")
    assert [order["currency"] for order in found.records[CustomerOrder]] == ["USD", "INR"]


def test_the_same_sale_is_known_again_however_its_numbers_are_written():
    def reference(row: str) -> str:
        found = run(f"{SALE},Amount", row, row_is="sale")
        return found.records[CustomerOrder][0]["order_ref"]

    assert reference("2026-02-03,TEA,2,100.50") == reference("2026-02-03,TEA,2.0,100.5")
    assert reference("2026-02-03,TEA,2,100.50") != reference("2026-02-03,TEA,2,100.51")


def test_a_total_at_the_end_is_not_a_sale():
    rows = ("2026-02-03,TEA,1,100", "2026-02-04,Total,1,100")
    found = run(f"{SALE},Amount", *rows, row_is="sale")
    assert len(found.records[CustomerOrder]) == 1
    assert "adds up others" in found.errors[0].reason


# --- Numbers that do not fit together ------------------------------------------


def misfits(header: str, *rows: str, **answers) -> list[str]:
    names = f"{BASE},{header}".split(",")
    found = run(f"{BASE},{header}", *rows, **answers)
    assert not found.questions, found.questions
    return find_misfits(found.rows, suggest_mapping(SALES, names))


def test_amounts_that_do_not_fit_the_price_are_named():
    rows = [f"A{number},2026-02-03,TEA,12,4300.25,4100.56" for number in range(1_000)]
    assert misfits("Amount,Unit price", *rows, "B,2026-02-03,TEA,2,200,100") == [
        "In 1,000 of 1,001 rows, Amount does not fit Qty times Unit price. Row 2 says 4,300.25, "
        "but 12 times 4,100.56 is 49,206.72. Revenue uses Amount, so make sure that it is the "
        "amount of the whole row."
    ]


@pytest.mark.parametrize(
    "row",
    [
        "2,236,100",  # with tax
        "2,120,100",  # with a large discount
        "-2,-200,100",  # a return
        "0,-50,100",  # a refund with nothing sent back
        "3,0,100",  # given away
    ],
)
def test_amounts_that_fit_are_not_named(row):
    assert misfits("Amount,Unit price", f"A1,2026-02-03,TEA,{row}") == []


def test_the_discount_explains_a_small_amount():
    row = "A1,2026-02-03,TEA,2,20,100,180"
    assert misfits("Amount,Unit price,Discount", row) == []


def test_costs_above_the_amounts_are_named():
    rows = ("A1,2026-02-03,TEA,12,4300.25,3700.46", "A2,2026-02-03,TEA,2,200,150")
    assert misfits("Amount,Unit cost", *rows, "A3,2026-02-03,TEA,1,200,150", cost_is="unit") == [
        "In 2 of 3 rows, the goods cost more than they were sold for, so profit will be too low if "
        "Unit cost is not the cost of one unit. In row 2, 12 times 3,700.46 is 44,405.52, and the "
        "sale was 4,300.25. If you are not sure, leave Unit cost empty."
    ]


def test_a_cost_of_the_whole_line_above_the_amount():
    rows = ("A1,2026-02-03,TEA,2,100,180", "A2,2026-02-03,TEA,2,200,150")
    assert misfits("Amount,Cost", rows[0], cost_is="line") == [
        "In 1 of 1 rows, the goods cost more than they were sold for, so profit will be too low if "
        "Cost is not the cost of the whole row. In row 2, the cost is 180, and the sale was 100. "
        "If you are not sure, leave Cost empty."
    ]
    assert misfits("Amount,Cost", *rows, cost_is="line") == []  # half can be true


def test_rows_that_do_not_count_are_not_looked_at():
    row = "A1,2026-02-03,TEA,2,5000,100,Cancelled"
    found = misfits("Amount,Unit price,Order status", row, statuses={"Cancelled": False})
    assert found == []
