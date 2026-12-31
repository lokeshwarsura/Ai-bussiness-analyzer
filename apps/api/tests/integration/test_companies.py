"""Companies, members, invitations, the owner's data controls and the demo."""

import io
import zipfile

from app.core.jobs import run_all
from app.core.models import Base
from tests.helpers import sales_csv

ONE_SALE = sales_csv("A1,1,TEA,2026-01-05,1,100")


def test_creating_a_company_makes_you_its_owner(asha):
    company = asha.create_company("Asha's Shop")
    me = asha.get("/me")
    assert [(item["id"], item["role"]) for item in me["companies"]] == [(company, "owner")]


def test_an_invitation_is_only_for_its_email_address(asha, ben, person, shop):
    body = {"email": "Ben@Example.com", "role": "analyst"}
    asha.send("POST", f"/organisations/{shop}/invitations", 201, json=body)
    invitation = ben.get("/me")["invitations"][0]
    assert invitation["company_name"] == "Asha's Shop"
    eve = person("eve@example.com")
    assert eve.get("/me")["invitations"] == []
    eve.send("POST", f"/invitations/{invitation['id']}/accept", 404)
    ben.send("POST", f"/invitations/{invitation['id']}/accept")
    assert ben.get(f"/organisations/{shop}")["role"] == "analyst"
    ben.send("POST", f"/invitations/{invitation['id']}/accept", 404)


def test_a_withdrawn_invitation_stops_working(asha, ben, shop):
    path = f"/organisations/{shop}/invitations"
    sent = asha.send("POST", path, 201, json={"email": ben.email, "role": "viewer"})
    asha.send("DELETE", f"{path}/{sent['id']}", 204)
    ben.send("POST", f"/invitations/{sent['id']}/accept", 404)


def test_the_last_owner_cannot_leave_or_step_down(asha, ben, shop):
    path = f"/organisations/{shop}/members/{asha.id}"
    asha.send("DELETE", path, 409)
    asha.send("PUT", path, 409, json={"role": "viewer"})
    asha.add_member(shop, ben, "owner")
    asha.send("PUT", path, 204, json={"role": "viewer"})
    assert asha.get(f"/organisations/{shop}")["role"] == "viewer"


def test_currency_is_fixed_once_there_is_data(asha, shop):
    body = {"name": "New", "currency": "USD", "timezone": "UTC", "financial_year_start_month": 1}
    done = asha.import_file(shop, "sales", ONE_SALE)
    assert "INR" in asha.send("PUT", f"/organisations/{shop}", 409, json=body)["detail"]
    asha.undo(shop, done)
    assert asha.send("PUT", f"/organisations/{shop}", json=body)["currency"] == "USD"


def test_export_holds_the_companys_data(asha, shop):
    asha.import_file(shop, "customers", "Customer ID,Region\nC1,=1+1\n")
    archive = zipfile.ZipFile(io.BytesIO(asha.get(f"/organisations/{shop}/export").content))
    assert "customer_order.csv" in archive.namelist()
    assert "'=1+1" in archive.read("customer.csv").decode()


def test_deleting_a_company_removes_every_row(asha, shop, owner_sql):
    asha.import_file(shop, "sales", ONE_SALE)
    path = f"/organisations/{shop}/delete"
    asha.send("POST", path, 422, json={"confirm_name": "wrong"})
    asha.send("POST", path, 204, json={"confirm_name": "Asha's Shop"})
    for table in Base.metadata.tables.values():
        if "organisation_id" in table.columns and table.name != "audit_log":
            left = owner_sql.execute(f"select count(*) from {table.name}").fetchone()
            assert left == (0,), table.name
    log = owner_sql.execute("select action from audit_log order by id desc limit 1").fetchone()
    assert log == ("company_deleted",)


def test_deleting_a_company_while_it_has_work_running(asha, shop, owner_sql, monkeypatch):
    """The worker holds the job. The owner gets an answer instead of a long wait."""
    monkeypatch.setattr("app.organisations.routes.PATIENCE", "100ms")
    asha.import_file(shop, "sales", ONE_SALE)
    path, name = f"/organisations/{shop}/delete", {"confirm_name": "Asha's Shop"}
    with owner_sql.transaction():
        owner_sql.execute("select id from job for update")
        assert "still running" in asha.send("POST", path, 409, json=name)["detail"]
    assert asha.get(f"/organisations/{shop}")["name"] == "Asha's Shop"
    asha.send("POST", path, 204, json=name)


def test_important_actions_are_logged(asha, ben, shop, owner_sql):
    asha.add_member(shop, ben, "viewer")
    asha.undo(shop, asha.import_file(shop, "sales", ONE_SALE))
    asha.get(f"/organisations/{shop}/export")
    actions = [item["action"] for item in asha.get(f"/organisations/{shop}/activity")]
    assert actions == [
        "data_exported",
        "import_undone",
        "import_committed",
        "file_added",
        "member_joined",
        "member_invited",
        "company_created",
    ]
    sign_ins = owner_sql.execute("select count(*) from audit_log where action = 'sign_in'")
    assert sign_ins.fetchone() == (2,)


def test_a_demo_that_failed_is_filled_when_somebody_asks_again(asha, monkeypatch, owner_sql):
    def broken(**_):
        raise RuntimeError("the database was busy")

    with monkeypatch.context() as broken_for_now:
        broken_for_now.setattr("app.demo.generate", broken)
        demo = asha.send("POST", "/demo-company", 201)["id"]
        asha.send("POST", "/demo-company", 201)  # still waiting: not queued twice
        run_all()
    jobs = "select count(*) from job where kind = 'seed_demo'"
    assert owner_sql.execute(jobs).fetchone() == (1,)
    assert asha.get(f"/organisations/{demo}/uploads") == []

    assert asha.send("POST", "/demo-company", 201)["id"] == demo
    run_all()
    assert len(asha.get(f"/organisations/{demo}/uploads")) == 6
    asha.send("POST", "/demo-company", 201)  # complete: nothing more to do
    assert owner_sql.execute(jobs).fetchone() == (2,)


def test_a_job_of_a_newer_version_does_not_stop_the_others(asha, shop, owner_sql):
    """After going back to an older version, or while two run at once."""
    owner_sql.execute(
        "insert into job (organisation_id, kind, payload) values (%s, 'from_the_future', '{}')",
        [shop],
    )
    asha.import_file(shop, "sales", ONE_SALE)
    assert asha.revenue(shop) == "100"
    found = owner_sql.execute("select status, error from job where kind = 'from_the_future'")
    status, error = found.fetchone()
    assert status == "failed"
    assert "does not know" in error


def test_the_demo_is_separate_labelled_and_complete(asha, shop):
    demo = asha.send("POST", "/demo-company", 201)
    assert demo["is_demo"] is True
    assert asha.send("POST", "/demo-company", 201)["id"] == demo["id"]
    run_all()
    uploads = asha.get(f"/organisations/{demo['id']}/uploads")
    assert {item["dataset"] for item in uploads} == {
        "products",
        "customers",
        "sales",
        "marketing",
        "reviews",
        "subscriptions",
    }
    assert all(item["status"] == "committed" and not item["rejected_count"] for item in uploads)
    figures = asha.figures(demo["id"], preset="last_12_months")
    assert all(figure["value"] is not None for figure in figures.values())
    assert asha.revenue(shop) is None

    attention = asha.get(f"/organisations/{demo['id']}/metrics/attention")
    assert attention[0]["product"] == "HP-402"


def test_tables_match_the_models(owner_sql):
    for table in Base.metadata.tables.values():
        columns = owner_sql.execute(
            "select column_name, is_nullable = 'YES' from information_schema.columns"
            " where table_name = %s and table_schema = 'public'",
            (table.name,),
        ).fetchall()
        expected = {column.name: column.nullable for column in table.columns}
        assert dict(columns) == expected, table.name
