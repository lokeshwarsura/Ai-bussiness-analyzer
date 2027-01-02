"""The import flow end to end: explained, confirmed, undone, never doubled."""

import io
import threading
from datetime import datetime

import pytest
from openpyxl import Workbook

from app.core import jobs
from app.core.config import get_settings
from app.core.jobs import run_all
from tests.helpers import SALES_HEADER, check_body, sales_csv

FIRST = sales_csv(
    "A1,1,TEA,2026-01-05,2,200", "A1,2,CUP,2026-01-05,1,50", "A2,1,TEA,2026-01-06,1,100"
)
WITHOUT_LINES = "Order ID,Product ID,Order date,Quantity,Line amount"


def preview_of(upload: dict) -> dict[str, str]:
    return {item["label"]: item["value"] for item in upload["preview"]}


def test_nothing_is_stored_before_confirming(asha, shop):
    checked = asha.check(shop, asha.upload(shop, "sales", FIRST))
    assert checked["status"] == "ready"
    preview = preview_of(checked)
    assert preview["Revenue"] == "350"
    assert (preview["Orders"], preview["Order lines"], preview["New rows"]) == ("2", "3", "3")
    assert asha.revenue(shop) is None
    assert asha.commit(shop, checked)["version"] == 1
    assert asha.revenue(shop) == "350"


def test_postgres_knows_about_the_rows_as_soon_as_they_are_imported(asha, shop, owner_sql):
    """Or it plans the first figures of a company for no data, which takes minutes."""
    asha.import_file(shop, "sales", FIRST)
    known = "select reltuples from pg_class where relname = %s"
    assert owner_sql.execute(known, ["order_line"]).fetchone() == (3,)
    assert owner_sql.execute(known, ["customer_order"]).fetchone() == (2,)


def test_bad_rows_are_explained_by_row_column_and_reason(asha, shop):
    content = sales_csv(
        "A1,1,TEA,2026-01-05,2,200",
        "A2,1,TEA,2026-02-31,1,100",
        "A3,1,TEA,2026-01-07,one,100",
        ",1,TEA,2026-01-07,1,100",
        "A5,1,TEA,2026-01-07,1,",
        "A6,1,TEA,2026-01-07,1,$9",
        "A7,1,TEA,2026-01-07,-1,100",
        "A8,1,TEA,2090-01-07,1,100",
    )
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    assert (checked["row_count"], checked["valid_count"], checked["rejected_count"]) == (8, 1, 7)
    errors = asha.get(f"/organisations/{shop}/uploads/{checked['id']}/errors")["items"]
    found = {error["row_number"]: (error["column_name"], error["reason"]) for error in errors}
    assert found[3] == ("Order date", "There is no such date")
    assert found[4] == ("Quantity", "This is not a number")
    assert found[5] == ("Order ID", "This is empty")
    assert found[6] == ("Line amount", "This is empty")
    assert "set to INR" in found[7][1]
    assert "return" in found[8][1]
    assert "future" in found[9][1]


def test_skipping_rows_needs_a_clear_yes_and_stays_visible(asha, shop):
    content = sales_csv("A1,1,TEA,2026-01-05,2,200", "A2,1,TEA,2026-01-06,x,100")
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    path = f"/organisations/{shop}/uploads/{checked['id']}/commit"
    asha.send("POST", path, 409, json={"skip_rejected": False})
    asha.commit(shop, checked, skip_rejected=True)
    revenue = asha.figures(shop)["revenue"]
    assert revenue["value"] == "200"
    assert revenue["provenance"]["excluded"][0]["count"] == 1


def test_uploading_the_same_file_twice_changes_nothing(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    again = asha.upload(shop, "sales", FIRST)
    assert again["already_imported"] is True
    checked = asha.check(shop, again)
    preview = preview_of(checked)
    assert (preview["New rows"], preview["Replacing earlier rows"]) == ("0", "3")
    asha.commit(shop, checked)
    figures = asha.figures(shop)
    assert (figures["revenue"]["value"], figures["orders"]["value"]) == ("350", "2")


def test_a_corrected_line_replaces_the_old_one_and_undo_brings_it_back(asha, shop):
    order_path = f"/organisations/{shop}/metrics/order"
    asha.import_file(shop, "sales", FIRST)
    fix = asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-08,1,90"))
    assert asha.revenue(shop) == "240"
    order = asha.get(order_path, order_id="A1")
    assert order["order_date"] == "2026-01-08"
    assert [(line["amount"], line["version"]) for line in order["lines"]] == [("50", 1), ("90", 2)]
    assert asha.undo(shop, fix)["status"] == "undone"
    assert asha.revenue(shop) == "350"
    assert asha.get(order_path, order_id="A1")["order_date"] == "2026-01-05"


def test_a_stored_line_that_a_newer_export_leaves_out_is_pointed_out(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    again = asha.check(shop, asha.upload(shop, "sales", FIRST))
    assert again["warnings"] == []
    newer = sales_csv("A1,1,TEA,2026-01-05,2,200", "A2,1,TEA,2026-01-06,1,100")
    one = asha.check(shop, asha.upload(shop, "sales", newer))
    assert one["warnings"] == [
        "1 line of order A1 is stored from an earlier import, and this file does not replace it, "
        "so it still counts. If it was removed since, undo the earlier import first."
    ]
    newer = sales_csv("A1,3,TEA,2026-01-05,2,200", "A2,2,TEA,2026-01-06,1,100")
    more = asha.check(shop, asha.upload(shop, "sales", newer))
    assert more["warnings"] == [
        "3 lines of 2 orders in this file are stored from an earlier import, and this file does "
        "not replace them, so they still count. The first is order A1. If they were removed "
        "since, undo the earlier import first."
    ]


def test_a_stored_line_that_does_not_count_is_not_pointed_out(asha, shop):
    header = f"{SALES_HEADER},Status"
    first = sales_csv(
        "A1,1,TEA,2026-01-05,2,200,Paid", "A1,2,CUP,2026-01-05,1,50,Cancelled", header=header
    )
    answers = {"answers": {"statuses": {"Paid": True, "Cancelled": False}}}
    asha.import_file(shop, "sales", first, **answers)
    newer = sales_csv("A1,1,TEA,2026-01-05,2,200,Paid", header=header)
    upload = asha.upload(shop, "sales", newer)
    assert asha.check(shop, upload, **answers)["warnings"] == []


def test_undoing_an_older_import_keeps_the_newer_correction(asha, shop):
    first = asha.import_file(shop, "sales", FIRST)
    fix = asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,90"))
    asha.undo(shop, first)
    assert asha.revenue(shop) == "90"
    asha.undo(shop, fix)
    assert asha.revenue(shop) is None


def test_undo_skips_versions_that_were_undone_before(asha, shop):
    asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,10"))
    second = asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,20"))
    third = asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,30"))
    asha.undo(shop, second)
    assert asha.revenue(shop) == "30"
    asha.undo(shop, third)
    assert asha.revenue(shop) == "10"


def test_an_import_cannot_be_undone_twice(asha, shop):
    done = asha.import_file(shop, "sales", FIRST)
    asha.undo(shop, done)
    asha.send("POST", f"/organisations/{shop}/uploads/{done['id']}/undo", 409)


def test_ambiguous_dates_stop_and_ask(asha, shop):
    content = sales_csv("A1,1,TEA,03/04/2026,1,100")
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    assert checked["status"] == "needs_answer"
    assert checked["questions"][0]["field"] == "date_format"
    answered = asha.check(shop, checked, date_format="mdy")
    assert answered["status"] == "ready"
    assert preview_of(answered)["First order"] == "2026-03-04"


def test_european_spreadsheet(asha, shop):
    content = SALES_HEADER.replace(",", ";") + "\nA1;1;TEA;25.04.2026;1;1.234,50\n"
    asha.import_file(shop, "sales", content.encode("utf-8-sig"))
    assert asha.revenue(shop) == "1234.5"


def test_excel_ids_match_csv_ids(asha, shop):
    workbook = Workbook()
    workbook.active.append(SALES_HEADER.split(","))
    workbook.active.append([1001.0, 1, "TEA", datetime(2026, 1, 5), 1, 99.5])
    buffer = io.BytesIO()
    workbook.save(buffer)
    asha.import_file(shop, "sales", buffer.getvalue(), "sales.xlsx")
    asha.import_file(shop, "sales", sales_csv("1001,1,TEA,2026-01-05,1,80"))
    assert asha.revenue(shop) == "80"


def test_one_order_cannot_have_two_dates(asha, shop):
    content = sales_csv(
        "A1,1,TEA,2026-01-05,1,100", "A1,2,CUP,2026-01-06,1,50", "A2,1,TEA,2026-01-05,1,7"
    )
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    assert (checked["valid_count"], checked["rejected_count"]) == (1, 2)


def test_the_same_product_twice_without_line_numbers(asha, shop):
    row = "A1,TEA,2026-01-05,1,100"
    content = sales_csv(row, row, header=WITHOUT_LINES)
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    assert checked["valid_count"] == 0
    path = f"/organisations/{shop}/uploads/{checked['id']}"
    assert "line number" in asha.get(f"{path}/errors")["items"][0]["reason"]
    asha.send("POST", f"{path}/commit", 422, json={"skip_rejected": True})


def test_changing_how_lines_are_identified_cannot_double_count(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    content = sales_csv("A1,TEA,2026-01-05,2,200", header=WITHOUT_LINES)
    checked = asha.check(shop, asha.upload(shop, "sales", content))
    assert checked["status"] == "failed"
    assert "count twice" in checked["failure"]


def test_two_people_confirming_at_once(asha, shop):
    """Both imports change the same line. One must win; neither may be added twice."""
    ready = [
        asha.check(shop, asha.upload(shop, "sales", sales_csv(f"A1,1,TEA,2026-01-05,1,{amount}")))
        for amount in (10, 20)
    ]
    for upload in ready:
        asha.send("POST", f"/organisations/{shop}/uploads/{upload['id']}/commit", json={})
    workers = [threading.Thread(target=run_all) for _ in range(2)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    uploads = asha.get(f"/organisations/{shop}/uploads")
    assert sorted(upload["version"] for upload in uploads) == [1, 2]
    winner = next(upload for upload in uploads if upload["version"] == 2)
    order = asha.get(f"/organisations/{shop}/metrics/order", order_id="A1")
    assert [line["upload_id"] for line in order["lines"]] == [winner["id"]]


@pytest.mark.parametrize(
    ("dataset", "content", "records"),
    [
        ("customers", "Customer ID,Sign-up date,Region\nC1,2026-01-01,NA\nC2,,South\n", 2),
        ("products", "Product ID,Name,Unit cost\nTEA,Green tea,60\n", 1),
        ("subscriptions", "Customer ID,Start date,End date,Plan,Price\nC1,2025-01-01,,Pro,99\n", 1),
        ("marketing", "Date,Channel,Spend,Clicks\n2026-01-01,Search,500,20\n", 1),
        ("reviews", "Product ID,Review text,Rating\nTEA,Good,5\nTEA,Good,5\n", 2),
    ],
)
def test_every_upload_type_imports_and_repeats_safely(asha, shop, dataset, content, records):
    for _ in range(2):
        asha.import_file(shop, dataset, content)
    found = {item["key"]: item for item in asha.get(f"/organisations/{shop}/completeness")}
    assert found[dataset]["records"] == records


def test_mapping_mistakes_are_refused(asha, shop):
    upload = asha.upload(shop, "sales", FIRST)
    path = f"/organisations/{shop}/uploads/{upload['id']}/check"
    mapping = {key: header for key, header in upload["mapping"].items() if key != "amount"}
    missing = asha.send("POST", path, 422, json=check_body(upload, mapping=mapping))
    assert "Line amount" in missing["detail"]
    twice = check_body(upload, mapping={**upload["mapping"], "amount": "Quantity"})
    assert "used twice" in asha.send("POST", path, 422, json=twice)["detail"]


def test_templates_hold_headings_only(asha):
    response = asha.get("/datasets/sales/template")
    assert response.text.lstrip("\ufeff").count("\n") == 1


def test_unusable_files_are_refused_at_the_door(asha, shop):
    refused = asha.upload(shop, "sales", b"%PDF-1.4", "a.pdf", status=422)
    assert "CSV or Excel" in refused["detail"]


def test_a_first_row_of_data_is_pointed_out_before_the_import(asha, shop):
    content = b"A1,TEA,2026-01-05,2,200\nA2,CUP,2026-01-06,1,50\n"
    upload = asha.upload(shop, "sales", content)
    assert upload["columns"] == ["A1", "TEA", "2026-01-05", "2", "200"]
    keys = ("order_id", "product", "order_date", "quantity", "amount")
    checked = asha.check(shop, upload, mapping=dict(zip(keys, upload["columns"], strict=True)))
    assert (checked["status"], checked["valid_count"]) == ("ready", 1)
    assert "Row 1 was taken for the column names" in checked["warnings"][0]


def test_rows_behind_an_open_quotation_mark_are_not_lost_in_silence(asha, shop):
    rows = [f"A{number},1,TEA,2026-01-05,1,10" for number in range(3000)]
    rows[2500] = 'A2500,1,"TEA,2026-01-05,1,10'
    upload = asha.upload(shop, "sales", sales_csv(*rows))
    checked = asha.check(shop, upload)
    assert checked["status"] == "failed"
    assert "quotation mark in row 2502 is never closed" in checked["failure"]


def test_a_job_that_kills_its_process_stops_after_three_tries(asha, shop, monkeypatch, owner_sql):
    upload = asha.upload(shop, "sales", FIRST)
    path = f"/organisations/{shop}/uploads/{upload['id']}"
    asha.send("POST", f"{path}/check", json=check_body(upload))

    class ProcessDied(BaseException):
        pass

    def die(session, payload):
        raise ProcessDied

    _, on_failure = jobs._handlers["check_upload"]
    monkeypatch.setitem(jobs._handlers, "check_upload", (die, on_failure))
    for _ in range(3):
        with pytest.raises(ProcessDied):
            jobs.run_next()
    jobs.run_next()
    assert asha.get(path)["status"] == "failed"
    assert owner_sql.execute("select status from job").fetchone() == ("failed",)
    assert jobs.run_next() is False


def test_a_file_that_needs_too_much_memory_fails_alone_and_at_once(asha, shop, monkeypatch):
    big, small = asha.upload(shop, "sales", FIRST), asha.upload(shop, "sales", FIRST)
    paths = [f"/organisations/{shop}/uploads/{upload['id']}" for upload in (big, small)]
    asha.send("POST", f"{paths[0]}/check", json=check_body(big))
    _, on_failure = jobs._handlers["check_upload"]

    def too_big(session, payload):
        raise MemoryError

    with monkeypatch.context() as during:
        during.setitem(jobs._handlers, "check_upload", (too_big, on_failure))
        assert jobs.run_next() is True

    failed = asha.get(paths[0])
    assert failed["status"] == "failed"
    assert "Split it into smaller files" in failed["failure"]
    assert asha.check(shop, small)["status"] == "ready"


def test_the_screen_can_say_how_large_a_file_may_be(asha, monkeypatch):
    assert asha.get("/upload-limits") == {"megabytes": 25, "rows": 200_000}
    monkeypatch.setenv("MAX_UPLOAD_ROWS", "50000")
    monkeypatch.setenv("MAX_UPLOAD_BYTES", str(8 * 1024 * 1024))
    get_settings.cache_clear()
    assert asha.get("/upload-limits") == {"megabytes": 8, "rows": 50_000}
    monkeypatch.undo()
    get_settings.cache_clear()
