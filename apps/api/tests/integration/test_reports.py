"""Making, reading and deleting reports, and who may do which."""

import io

import pytest
from openpyxl import load_workbook
from pypdf import PdfReader

from app.core.config import get_settings
from app.core.jobs import run_all, run_next
from app.reports import tasks
from tests.helpers import sales_csv

MARCH = {"preset": "custom", "start": "2026-03-01", "end": "2026-03-31"}
SOLD = [f"A{day},1,TEA,2026-03-{day:02},1,100" for day in range(1, 11)]


def ask(person, company, status=201, **body):
    return person.send("POST", f"/organisations/{company}/reports", status, json=body or MARCH)


def listed(person, company, **page) -> list[dict]:
    return person.get(f"/organisations/{company}/reports", **page)["reports"]


def file(person, company, report, form="xlsx", status=200):
    return person.get(f"/organisations/{company}/reports/{report['id']}/file/{form}", status)


def book(person, company, report):
    return load_workbook(io.BytesIO(file(person, company, report).content))


def pdf_text(person, company, report) -> str:
    pages = PdfReader(io.BytesIO(file(person, company, report, "pdf").content)).pages
    return " ".join(" ".join(page.extract_text() for page in pages).split())


def made(person, company, **body) -> dict:
    report = ask(person, company, **body)
    run_all()
    (found,) = [item for item in listed(person, company) if item["id"] == report["id"]]
    assert found["status"] == "ready", found["failure"]
    return found


def value_of(workbook, label):
    return next(row[2].value for row in workbook["Figures"].iter_rows() if row[1].value == label)


@pytest.fixture
def sold(asha, shop) -> dict:
    return asha.import_file(shop, "sales", sales_csv(*SOLD))


def test_from_asking_to_both_files(asha, shop, sold):
    assert listed(asha, shop) == []
    report = ask(asha, shop)
    assert (report["status"], report["period"]) == (
        "waiting",
        {"start": "2026-03-01", "end": "2026-03-31"},
    )
    file(asha, shop, report, status=409)
    run_all()
    (ready,) = listed(asha, shop)
    assert (ready["status"], ready["failure"], ready["outdated"]) == ("ready", None, False)
    assert ready["finished_at"]
    assert value_of(book(asha, shop, ready), "Revenue") == 1000
    assert "₹1,000.00" in pdf_text(asha, shop, ready)
    pdf = file(asha, shop, ready, "pdf")
    assert pdf.headers["content-type"] == "application/pdf"
    assert pdf.headers["content-disposition"] == (
        'attachment; filename="report-2026-03-01-to-2026-03-31.pdf"'
    )
    file(asha, shop, ready, "docx", status=422)


def test_presets_are_fixed_when_asked_for(asha, shop, sold):
    report = ask(asha, shop, preset="last_30_days")
    assert report["period"] == {"start": "2026-02-09", "end": "2026-03-10"}
    # A later import finishes before the report is made.
    checked = asha.check(
        shop, asha.upload(shop, "sales", sales_csv("B1,1,TEA,2026-06-01,1,50", *SOLD[:1]))
    )
    assert checked["status"] == "ready"
    (ready,) = listed(asha, shop)
    assert ready["period"] == {"start": "2026-02-09", "end": "2026-03-10"}


def test_who_may_do_what(asha, ben, shop, sold, owner_sql):
    report = made(asha, shop)
    asha.add_member(shop, ben, "viewer")
    assert listed(ben, shop) == [report]
    file(ben, shop, report, "pdf")
    ask(ben, shop, 403)
    ben.send("DELETE", f"/organisations/{shop}/reports/{report['id']}", 403)
    asha.send("PUT", f"/organisations/{shop}/members/{ben.id}", 204, json={"role": "analyst"})
    ben.send("DELETE", f"/organisations/{shop}/reports/{report['id']}", 204)
    assert listed(ben, shop) == []
    file(ben, shop, report, status=404)
    assert owner_sql.execute("select count(*) from report_file").fetchone() == (0,)
    activity = asha.get(f"/organisations/{shop}/activity")
    done = [(item["action"], item["email"]) for item in activity if "report" in item["action"]]
    assert done == [
        ("report_deleted", ben.email),
        ("report_downloaded", ben.email),
        ("report_made", asha.email),
    ]
    assert activity[-1]["action"] == "company_created"


def test_a_report_of_another_company_is_not_there(asha, ben, shop, sold):
    report = made(asha, shop)
    mine = ben.create_company("Ben's Shop")
    for form in ("pdf", "xlsx"):
        file(ben, mine, report, form, status=404)
    ben.send("DELETE", f"/organisations/{mine}/reports/{report['id']}", 404)
    assert listed(ben, mine) == []
    assert len(listed(asha, shop)) == 1


def test_a_report_never_changes_and_says_when_the_data_did(asha, shop, sold):
    report = made(asha, shop)
    before = file(asha, shop, report).content
    later = asha.import_file(shop, "sales", sales_csv("C1,1,TEA,2026-03-20,1,500"))
    (old,) = listed(asha, shop)
    assert old["outdated"] is True
    assert file(asha, shop, report).content == before
    assert value_of(book(asha, shop, made(asha, shop)), "Revenue") == 1500
    asha.undo(shop, later)
    newest, oldest = listed(asha, shop)
    assert (newest["outdated"], oldest["outdated"]) == (True, False)


def test_an_import_that_finishes_while_a_report_waits(asha, shop, sold):
    """The analyses of the new data are queued after the report. It waits for them."""
    path = f"/organisations/{shop}/uploads"
    checked = asha.check(shop, asha.upload(shop, "sales", sales_csv("C1,1,TEA,2026-03-20,1,500")))
    asha.send("POST", f"{path}/{checked['id']}/commit", json={"skip_rejected": False})
    report = ask(asha, shop)
    run_all()
    (ready,) = listed(asha, shop)
    assert (ready["id"], ready["status"], ready["outdated"]) == (report["id"], "ready", False)
    found = book(asha, shop, ready)
    assert value_of(found, "Revenue") == 1500
    about = {row[0].value: row[1].value for row in found["About"].iter_rows(max_col=2)}
    assert "being worked out" not in about["Expected revenue"]


def test_data_that_changes_while_a_report_is_made(asha, shop, sold, monkeypatch):
    """No report has some figures from before an import and some from after it."""
    build, calls = tasks.sections_of, []

    def undone_meanwhile(chosen, now):
        document = build(chosen, now)
        if not calls:
            asha.undo(shop, sold)
        calls.append(document)
        return document

    monkeypatch.setattr(tasks, "sections_of", undone_meanwhile)
    ask(asha, shop)
    while run_next():
        pass
    (ready,) = listed(asha, shop)
    assert (ready["status"], ready["outdated"], len(calls)) == ("ready", False, 2)
    assert value_of(book(asha, shop, ready), "Revenue") == "Not available"


def test_a_report_waits_for_the_analyses_of_a_change_while_it_is_made(
    asha, shop, sold, monkeypatch
):
    more = asha.import_file(shop, "sales", sales_csv("C1,1,TEA,2026-03-20,1,500"))
    build, calls = tasks.sections_of, []

    def undone_meanwhile(chosen, now):
        document = build(chosen, now)
        if not calls:
            asha.undo(shop, more)
        calls.append(document)
        return document

    monkeypatch.setattr(tasks, "sections_of", undone_meanwhile)
    ask(asha, shop)
    while run_next():
        pass
    (ready,) = listed(asha, shop)
    assert (ready["status"], ready["outdated"]) == ("ready", False)
    found = book(asha, shop, ready)
    assert value_of(found, "Revenue") == 1000
    about = {row[0].value: row[1].value for row in found["About"].iter_rows(max_col=2)}
    assert "being worked out" not in about["Expected revenue"]


def test_data_that_never_stops_changing(asha, shop, sold, monkeypatch):
    monkeypatch.setattr(tasks, "committed_uploads", lambda *_: [object()])
    monkeypatch.setattr(tasks, "LOOKS", 2)
    ask(asha, shop)
    while run_next():
        pass
    monkeypatch.undo()
    assert [report["status"] for report in listed(asha, shop)] == ["failed"]


def test_old_reports_can_still_be_reached(asha, shop, sold):
    first, second, third = (ask(asha, shop)["id"] for _ in range(3))
    path = f"/organisations/{shop}/reports"
    newest = asha.get(path, limit=2)
    assert (newest["total"], [item["id"] for item in newest["reports"]]) == (3, [third, second])
    assert [item["id"] for item in listed(asha, shop, limit=2, offset=2)] == [first]


def test_a_failed_report_says_so_and_can_be_deleted(asha, shop, sold, monkeypatch):
    def broken(*_):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(tasks, "sections_of", broken)
    report = ask(asha, shop)
    run_all()
    (failed,) = listed(asha, shop)
    assert failed["status"] == "failed"
    assert "secret" not in failed["failure"]
    file(asha, shop, report, status=409)
    asha.send("DELETE", f"/organisations/{shop}/reports/{report['id']}", 204)
    assert listed(asha, shop) == []


def test_deleted_while_it_waits(asha, shop, sold):
    report = ask(asha, shop)
    asha.send("DELETE", f"/organisations/{shop}/reports/{report['id']}", 204)
    run_all()
    assert listed(asha, shop) == []


def test_without_data_there_is_nothing_to_report(asha, shop):
    problem = ask(asha, shop, 409)
    assert problem["detail"] == "Add your data first."


def test_dates_that_make_no_sense(asha, shop, sold):
    ask(asha, shop, 422, preset="custom", start="2026-03-31", end="2026-03-01")
    ask(asha, shop, 422, preset="custom")
    ask(asha, shop, 422, preset="custom", start="0026-03-01", end="2026-03-01")


def test_a_limit_for_each_hour(asha, shop, sold, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_reports_per_hour", 2)
    ask(asha, shop)
    ask(asha, shop)
    assert "a lot of reports" in ask(asha, shop, 429)["detail"]
    # Deleting one does not take back the work it was.
    asha.send("DELETE", f"/organisations/{shop}/reports/{listed(asha, shop)[0]['id']}", 204)
    ask(asha, shop, 429)


def test_a_company_without_sales(asha, shop):
    asha.import_file(
        shop, "marketing", "Date,Channel,Spend\n2026-03-01,Social,100\n2026-03-05,Search,50\n"
    )
    report = made(asha, shop, preset="all")
    assert report["period"] == {"start": "2026-03-01", "end": "2026-03-05"}
    found = book(asha, shop, report)
    assert (value_of(found, "Spend"), value_of(found, "Revenue")) == (150, "Not available")
    assert "Upload your sales" in pdf_text(asha, shop, report)


def test_a_company_with_nothing_that_has_a_date_range(asha, shop):
    reviews = "".join(f"MUG,The handle broke {number},1\n" for number in range(60))
    asha.import_file(shop, "reviews", "Product ID,Review,Rating\n" + reviews)
    report = made(asha, shop, preset="last_30_days")
    assert report["period"] is None
    assert "Reviews by product" in book(asha, shop, report).sheetnames


def test_a_period_without_orders(asha, shop, sold):
    report = made(asha, shop, preset="custom", start="2025-01-01", end="2025-01-31")
    found = book(asha, shop, report)
    assert value_of(found, "Revenue") in (0, "Not available")
    about = {row[0].value: row[1].value for row in found["About"].iter_rows(max_col=2)}
    assert about["Performance"] == "There are no orders in this period."


def test_names_from_a_file_are_only_text(asha, shop):
    asha.import_file(
        shop, "products", 'Product ID,Name\nTEA,"=HYPERLINK(""http://x"",""y"")"\n', "products.csv"
    )
    asha.import_file(shop, "sales", sales_csv(*SOLD))
    found = book(asha, shop, made(asha, shop))
    (cell,) = [row[0] for row in found["Performance"].iter_rows() if "HYPER" in str(row[0].value)]
    assert (cell.data_type, cell.quotePrefix) == ("s", True)
