"""Uploading a file without saying what it is."""

import pytest

from tests.helpers import check_body, sales_csv

SALES = "Order ID,Date,SKU,Qty,Amount\n1,2026-05-13,A,1,100\n"
REGISTER = (
    "Harbour Traders,,,,\nSales Register,,,,\nVoucher No,Date,Item Code,Qty,Amount\n"
    "1,2026-05-13,A,1,100\n2,2026-05-14,B,2,300\nGrand Total,,,3,400\n"
)
ADVERTS = "Day,Campaign name,Amount spent,Impressions\n2026-05-13,Spring,50,1000\n"
NAMES = "SKU,Product Name,Category\nA,Tea,Drinks\n"
MIXED = "product_id,product_name,rating,review_content\nA,Tea,5,Lovely\n"


def layout(person, company: str, upload: dict, status: int = 200, **choices) -> dict:
    path = f"/organisations/{company}/uploads/{upload['id']}/layout"
    return person.send("POST", path, status, json=choices)


def test_a_file_says_what_it_is(asha, shop):
    upload = asha.upload(shop, None, SALES)
    assert (upload["dataset"], upload["heading_row"]) == ("sales", 1)
    assert upload["mapping"]["amount"] == "Amount"
    checked = asha.check(shop, upload)
    assert checked["status"] == "ready"
    asha.commit(shop, checked)
    assert asha.revenue(shop) == "100"


def test_an_unclear_file_waits_for_the_person(asha, shop):
    upload = asha.upload(shop, None, MIXED)
    assert (upload["dataset"], upload["mapping"]) == (None, {})
    fitting = {guess["dataset"] for guess in upload["guesses"] if guess["fits"]}
    assert fitting == {"products", "reviews"}
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    answer = asha.send("POST", path, 409, json=check_body(upload))
    assert answer["detail"] == "Choose what this file contains first."
    upload = layout(asha, shop, upload, dataset="reviews")
    assert upload["mapping"]["body"] == "review_content"
    assert asha.check(shop, upload)["status"] == "ready"


def test_an_unknown_file_lists_what_each_type_needs(asha, shop):
    upload = asha.upload(shop, None, "Store,Dept,Weekly_Sales\n1,1,24924.5\n")
    assert upload["dataset"] is None
    needs = {guess["dataset"]: guess["missing"] for guess in upload["guesses"]}
    assert needs["sales"][:2] == ["Order ID", "Order date"]
    assert not any(guess["fits"] for guess in upload["guesses"])


def test_the_person_can_correct_the_type(asha, shop):
    upload = asha.upload(shop, None, SALES)
    upload = layout(asha, shop, upload, dataset="products")
    assert (upload["dataset"], upload["mapping"]) == ("products", {"product_id": "SKU"})
    layout(asha, shop, upload, 422, dataset="invoices")


def test_headings_below_a_title(asha, shop):
    upload = asha.upload(shop, None, REGISTER)
    assert (upload["dataset"], upload["heading_row"]) == ("sales", 3)
    assert upload["top_rows"][0] == {"row": 1, "text": "Harbour Traders"}
    checked = asha.check(shop, upload)
    assert (checked["valid_count"], checked["rejected_count"]) == (2, 1)
    errors = asha.get(f"/organisations/{shop}/uploads/{upload['id']}/errors")["items"]
    assert [(error["row_number"], error["reason"]) for error in errors] == [
        (6, "This row adds up others, so it is not an entry of its own")
    ]
    asha.commit(shop, checked, skip_rejected=True)
    assert asha.revenue(shop) == "400"


def test_a_total_is_never_a_customer(asha, shop):
    checked = asha.check(
        shop, asha.upload(shop, "customers", "Customer ID,Region\nC1,Goa\nTotal,\n")
    )
    assert (checked["valid_count"], checked["rejected_count"]) == (1, 1)


def test_the_heading_row_can_be_changed(asha, shop):
    upload = layout(asha, shop, asha.upload(shop, "sales", REGISTER), heading_row=4)
    assert (upload["heading_row"], upload["columns"][0]) == (4, "1")
    upload = layout(asha, shop, upload, heading_row=3)
    assert upload["columns"][0] == "Voucher No"
    layout(asha, shop, upload, 422, heading_row=99)


def test_one_value_for_the_whole_file(asha, shop):
    upload = asha.upload(shop, None, ADVERTS)
    assert upload["dataset"] == "marketing"
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    body = check_body(upload)
    assert "Choose the column for Channel" in asha.send("POST", path, 422, json=body)["detail"]
    checked = asha.check(shop, upload, fixed_values={"channel": " Facebook "})
    assert (checked["status"], checked["fixed_values"]) == ("ready", {"channel": "Facebook"})
    asha.commit(shop, checked)
    report = asha.get(f"/organisations/{shop}/metrics/marketing/summary", preset="all")
    assert "Facebook" in str(report)
    sources = [source for source in _sources(report) if source["typed"]]
    assert sources[0]["typed"] == {"Channel": "Facebook"}


def _sources(value) -> list[dict]:
    if isinstance(value, dict):
        found = value.get("uploads") or []
        return [*found, *(item for part in value.values() for item in _sources(part))]
    return [item for part in value for item in _sources(part)] if isinstance(value, list) else []


@pytest.mark.parametrize(
    ("fixed", "message"),
    [
        ({"spend": "5"}, "Spend cannot be one value for the whole file"),
        ({"campaign": "Spring"}, "Campaign has a column and a value"),
        ({"channel": "x" * 201}, "200 characters"),
        ({"channel": "  "}, "at least 1 character"),
    ],
)
def test_what_cannot_be_typed_for_a_whole_file(asha, shop, fixed, message):
    upload = asha.upload(shop, "marketing", ADVERTS)
    body = check_body(upload, fixed_values=fixed)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    assert message in str(asha.send("POST", path, 422, json=body)["detail"])


# --- The next file of the same system ------------------------------------------

EXPORT = "Order ID,Date,SKU,Qty,Net,Gross,State of it\n{},2026-05-13,A,1,100,118,{}\n"
STATUSES = {"Done": True, "Void": False}


@pytest.fixture
def first_month(asha, shop) -> dict:
    upload = asha.upload(shop, "sales", EXPORT.format("1", "Done"), "april.csv")
    mapping = upload["mapping"] | {"amount": "Net", "status": "State of it"}
    checked = asha.check(
        shop, upload, mapping=mapping, answers={"statuses": STATUSES}, tax="excluded"
    )
    return asha.commit(shop, checked)


def test_the_second_file_needs_no_new_choice(asha, shop, first_month):
    upload = asha.upload(shop, None, EXPORT.format("2", "Void"), "may.csv")
    assert upload["mapping"] == first_month["mapping"]
    assert (upload["answers"]["statuses"], upload["tax"]) == (STATUSES, "excluded")
    assert upload["started_from"]["filename"] == "april.csv"
    checked = asha.check(shop, upload, answers=upload["answers"], tax=upload["tax"])
    assert checked["status"] == "ready"


def test_a_new_status_is_still_asked_about(asha, shop, first_month):
    upload = asha.upload(shop, None, EXPORT.format("2", "Returned"))
    checked = asha.check(shop, upload, answers=upload["answers"], tax=upload["tax"])
    assert [question["field"] for question in checked["questions"]] == ["statuses"]


def test_a_changed_heading_starts_afresh(asha, shop, first_month):
    upload = asha.upload(shop, None, EXPORT.format("2", "Done").replace("Net", "Net sum"))
    assert upload["started_from"] is None
    assert "amount" not in upload["mapping"]


def test_an_undone_import_is_not_remembered(asha, shop, first_month):
    asha.undo(shop, first_month)
    assert asha.upload(shop, None, EXPORT.format("2", "Done"))["started_from"] is None


def test_a_corrected_type_is_remembered(asha, shop):
    upload = layout(asha, shop, asha.upload(shop, None, NAMES), dataset="customers")
    assert upload["started_from"] is None
    mapping = {"customer_id": "SKU"}
    asha.commit(shop, asha.check(shop, upload, mapping=mapping))
    upload = asha.upload(shop, None, NAMES.replace("Tea", "Cup"))
    assert (upload["dataset"], upload["mapping"]) == ("customers", mapping)
    assert upload["started_from"]


def test_of_two_earlier_types_the_one_that_fits_is_taken(asha, shop, first_month):
    upload = asha.upload(shop, "customers", EXPORT.format("1", "Done"))
    asha.commit(shop, asha.check(shop, upload, mapping={"customer_id": "SKU"}))
    upload = asha.upload(shop, None, EXPORT.format("2", "Done"))
    assert (upload["dataset"], upload["tax"]) == ("sales", "excluded")
    upload = layout(asha, shop, upload, dataset="customers")
    assert upload["mapping"] == {"customer_id": "SKU"}
    assert upload["started_from"]


def test_a_chosen_type_stays_when_the_heading_row_changes(asha, shop):
    upload = layout(asha, shop, asha.upload(shop, None, REGISTER), dataset="customers")
    upload = layout(asha, shop, upload, heading_row=4)
    upload = layout(asha, shop, upload, heading_row=3)
    assert upload["dataset"] == "customers"


def test_the_currency_of_an_earlier_file_goes_with_its_other_choices(asha, shop):
    asha.import_file(shop, None, SALES, currency="USD")
    upload = asha.upload(shop, None, SALES.replace("100", "200"))
    assert (upload["currency"], bool(upload["started_from"])) == ("USD", True)
    upload = layout(asha, shop, upload, dataset="products")
    assert (upload["currency"], upload["started_from"]) == ("INR", None)


@pytest.mark.parametrize("change", [{"heading_row": 4}, {"dataset": "products"}])
def test_a_check_for_another_layout_than_the_stored_one_is_refused(asha, shop, change):
    on_screen = asha.upload(shop, None, REGISTER)
    layout(asha, shop, on_screen, **change)
    path = f"/organisations/{shop}/uploads/{on_screen['id']}/check"
    answer = asha.send("POST", path, 409, json=check_body(on_screen))
    assert answer["detail"] == "This file was changed in another window. Load this page again."


def test_a_product_may_be_called_total(asha, shop):
    checked = asha.check(shop, asha.upload(shop, "products", "Product ID,Name\nA,Total\nB,Tea\n"))
    assert (checked["valid_count"], checked["rejected_count"]) == (2, 0)


def test_a_total_for_all_channels_is_no_channel(asha, shop):
    rows = "Date,Channel,Spend\n2026-05-13,Search,5\n2026-05-13,Total,5\n"
    checked = asha.check(shop, asha.upload(shop, "marketing", rows))
    assert (checked["valid_count"], checked["rejected_count"]) == (1, 1)


def test_a_grand_total_is_not_an_order_without_a_status(asha, shop):
    rows = "Order ID,Date,SKU,Qty,Amount,Status\n1,2026-05-13,A,1,5,Paid\nGrand Total,,,1,5,\n"
    checked = asha.check(shop, asha.upload(shop, None, rows))
    asked = [item["value"] for question in checked["questions"] for item in question["items"]]
    assert asked == ["Paid"]


def test_choosing_another_type_forgets_the_last_import(asha, shop, first_month):
    upload = asha.upload(shop, None, EXPORT.format("2", "Done"))
    upload = layout(asha, shop, upload, dataset="products")
    assert (upload["started_from"], upload["tax"]) == (None, None)


def test_another_company_never_sees_those_choices(asha, ben, shop, first_month):
    other = ben.create_company("Ben's Shop")
    upload = ben.upload(other, None, EXPORT.format("2", "Done"))
    assert (upload["started_from"], upload["tax"], upload["answers"]["statuses"]) == (None,) * 3


def test_viewers_cannot_choose_the_type(asha, ben, shop):
    asha.add_member(shop, ben, "viewer")
    upload = asha.upload(shop, None, MIXED)
    layout(ben, shop, upload, 403, dataset="reviews")


def test_a_finished_import_cannot_change_its_type(asha, shop):
    done = asha.import_file(shop, "sales", sales_csv("1,1,A,2026-05-13,1,100"))
    layout(asha, shop, done, 409, dataset="products")


def test_a_long_product_name_is_stored_whole(asha, shop, owner_sql):
    name = "x" * 485
    asha.import_file(shop, None, f"SKU,Product Name,Category\nA,{name},Cables\n")
    assert owner_sql.execute("select name from product").fetchone() == (name,)
