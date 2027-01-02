"""Company A cannot read or change company B's data.

The route tests walk the API's own description, so a new endpoint is covered
the day it is added. The database tests skip the API and use raw SQL.
"""

import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.db import app_engine, new_session, worker_engine
from app.main import app
from tests.helpers import API, sales_csv

METHODS = ("get", "post", "put", "patch", "delete")
COMPANY_ROUTES = [
    (method.upper(), path.removeprefix(API))
    for path, operations in app.openapi()["paths"].items()
    if "{organisation_id}" in path
    for method in operations
    if method in METHODS
]
# Every other route. A new one belongs here only if it tells nothing about a company.
FOR_EVERYBODY = {("GET", "/health"), ("GET", "/status")}
FOR_SIGNED_IN = {
    ("GET", "/me"),
    ("GET", "/upload-limits"),
    ("GET", "/datasets"),
    ("GET", "/datasets/{dataset}/template"),
    ("POST", "/organisations"),
    ("POST", "/demo-company"),
    ("POST", "/invitations/{invitation_id}/accept"),
    ("POST", "/invitations/{invitation_id}/decline"),
}
# What every member may do, because it only touches their own questions and texts.
OWN_WRITES = [
    (method, f"/organisations/{{organisation_id}}/assistant/{path}")
    for method, path in (
        ("POST", "questions"),
        ("DELETE", "questions"),
        ("POST", "writings"),
        ("DELETE", "writings/{writing_id}"),
    )
]
WRITE_ROUTES = [route for route in COMPANY_ROUTES if route[0] != "GET" and route not in OWN_WRITES]
OWNER_READS = [
    ("GET", f"/organisations/{{organisation_id}}/{name}")
    for name in ("people", "activity", "export")
]
ORG_TABLES = (
    "membership",
    "invitation",
    "audit_log",
    "job",
    "upload",
    "upload_file",
    "upload_error",
    "customer",
    "product",
    "customer_order",
    "order_line",
    "subscription",
    "marketing_spend",
    "review",
    "analysis_run",
    "report",
    "report_file",
    "question",
)
# The worker reads the whole queue, and has no access to the other three.
NOT_FOR_WORKER = ("membership", "invitation", "audit_log", "job")
READS = [(app_engine, table) for table in ORG_TABLES] + [
    (worker_engine, table) for table in ORG_TABLES if table not in NOT_FOR_WORKER
]


def fill(path: str, company: str, upload: str, member: str) -> str:
    return (
        path.replace("{organisation_id}", company)
        .replace("{upload_id}", upload)
        .replace("{user_id}", member)
        .replace("{invitation_id}", str(uuid.uuid4()))
        .replace("{dimension}", "product")
        .replace("{kind}", "churn_risk")
        .replace("{report_id}", str(uuid.uuid4()))
        .replace("{format}", "pdf")
    )


@pytest.fixture
def imported(asha, shop) -> str:
    return asha.import_file(shop, "sales", sales_csv("A1,1,TEA,2026-01-05,1,100"))["id"]


def snapshot(owner_sql) -> list:
    tables = ("organisation", *ORG_TABLES)
    return [owner_sql.execute(f"select * from {t} order by 1, 2").fetchall() for t in tables]


def test_the_route_list_is_real():
    assert len(COMPANY_ROUTES) > 20
    assert {route[0] for route in COMPANY_ROUTES} >= {"GET", "POST", "PUT", "DELETE"}


@pytest.mark.parametrize(("method", "path"), COMPANY_ROUTES)
def test_outsiders_get_404_and_change_nothing(method, path, asha, ben, shop, imported, owner_sql):
    ben.create_company("Ben's Shop")
    before = snapshot(owner_sql)
    response = ben.request(method, fill(path, shop, imported, asha.id))
    assert response.status_code == 404
    assert "Asha" not in response.text
    assert snapshot(owner_sql) == before


@pytest.mark.parametrize(("method", "path"), COMPANY_ROUTES)
def test_signed_out_gets_401(method, path, client):
    url = API + fill(path, str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4()))
    assert client.request(method, url).status_code == 401


def test_every_route_without_a_company_is_known():
    assert {
        (method.upper(), path.removeprefix(API))
        for path, operations in app.openapi()["paths"].items()
        if "{organisation_id}" not in path
        for method in operations
        if method in METHODS
    } == FOR_EVERYBODY | FOR_SIGNED_IN


@pytest.mark.parametrize(("method", "path"), sorted(FOR_SIGNED_IN))
def test_routes_without_a_company_need_a_sign_in_too(method, path, client):
    url = API + path.replace("{invitation_id}", str(uuid.uuid4())).replace("{dataset}", "sales")
    assert client.request(method, url).status_code == 401


@pytest.mark.parametrize(("method", "path"), WRITE_ROUTES + OWNER_READS)
def test_viewers_cannot_write(method, path, asha, ben, shop, imported, owner_sql):
    asha.add_member(shop, ben, "viewer")
    before = snapshot(owner_sql)
    response = ben.request(method, fill(path, shop, imported, asha.id))
    assert response.status_code == 403
    assert snapshot(owner_sql) == before


@pytest.mark.parametrize("name", ["invitations", "delete"])
def test_analysts_cannot_manage_the_company(name, asha, ben, shop):
    asha.add_member(shop, ben, "analyst")
    assert ben.request("POST", f"/organisations/{shop}/{name}").status_code == 403


def test_nobody_else_can_say_what_a_file_contains(asha, ben, shop):
    mine = ben.create_company("Ben's Shop")
    draft = asha.upload(shop, None, "Store,Size\nA,1\n")["id"]
    for company in (shop, mine):
        path = f"/organisations/{company}/uploads/{draft}/layout"
        ben.send("POST", path, 404, json={"dataset": "sales"})


def test_using_your_own_company_to_reach_another_ones_upload(asha, ben, shop, imported):
    mine = ben.create_company("Ben's Shop")
    ben.get(f"/organisations/{mine}/uploads/{imported}", status=404)
    ben.send("POST", f"/organisations/{mine}/uploads/{imported}/undo", 404)
    assert asha.revenue(shop) == "100"


def test_a_removed_member_loses_access_at_once(asha, ben, shop):
    asha.add_member(shop, ben, "analyst")
    ben.get(f"/organisations/{shop}")
    asha.send("DELETE", f"/organisations/{shop}/members/{ben.id}", 204)
    ben.get(f"/organisations/{shop}", status=404)


# --- The database on its own ---------------------------------------------------


def test_the_database_hides_other_companies(asha, ben, shop, imported, owner_sql):
    other = ben.create_company("Ben's Shop")
    filled = owner_sql.execute(
        "select count(*) from order_line where organisation_id = %s", (shop,)
    ).fetchone()
    assert filled == (1,)
    for engine, table in READS:
        with new_session(engine(), organisation_id=uuid.UUID(other)) as session:
            query = text(f"select count(*) from {table} where organisation_id = :id")
            assert session.execute(query, {"id": shop}).scalar() == 0, table


def test_with_no_company_set_the_database_shows_nothing(asha, shop, imported):
    with new_session(app_engine()) as session:
        for table in ("organisation", "app_user", *ORG_TABLES):
            assert session.execute(text(f"select count(*) from {table}")).scalar() == 0, table


def test_the_database_hides_questions_from_colleagues(asha, ben, shop, owner_sql):
    asha.add_member(shop, ben, "owner")
    owner_sql.execute(
        "insert into question (id, organisation_id, user_id, question)"
        " values (gen_random_uuid(), %s, %s, 'What does Ben earn?')",
        (shop, asha.id),
    )
    for person, seen in ((asha, 1), (ben, 0)):
        company, user = uuid.UUID(shop), uuid.UUID(person.id)
        with new_session(app_engine(), organisation_id=company, user_id=user) as session:
            assert session.execute(text("select count(*) from question")).scalar() == seen
            assert session.execute(text("delete from question")).rowcount == seen
            session.rollback()


def test_the_database_refuses_rows_for_another_company(asha, ben, shop, imported):
    other = ben.create_company("Ben's Shop")
    with (
        new_session(app_engine(), organisation_id=uuid.UUID(other)) as session,
        pytest.raises(DBAPIError, match="row-level security"),
    ):
        session.execute(
            text(
                "insert into product (organisation_id, upload_id, row_number, natural_key,"
                " product_ref, name, currency) values (:o, :u, 1, 'k', 'p', 'n', 'INR')"
            ),
            {"o": shop, "u": imported},
        )


def test_the_database_ignores_changes_to_another_company(asha, ben, shop, imported):
    other = ben.create_company("Ben's Shop")
    with new_session(app_engine(), organisation_id=uuid.UUID(other)) as session:
        assert session.execute(text("update order_line set amount = 0")).rowcount == 0
        assert session.execute(text("delete from upload")).rowcount == 0
        session.commit()
    assert asha.revenue(shop) == "100"


def test_every_company_table_is_protected(owner_sql):
    """Catches a future table that forgets row-level security."""
    unprotected = owner_sql.execute(
        "select c.relname from pg_class c join pg_attribute a on a.attrelid = c.oid"
        " where c.relkind = 'r' and a.attname = 'organisation_id' and not c.relrowsecurity"
    ).fetchall()
    assert unprotected == []


def test_the_app_roles_have_no_special_powers(owner_sql):
    rows = owner_sql.execute(
        "select rolsuper, rolbypassrls, rolcreaterole, rolcreatedb from pg_roles"
        " where rolname in ('analyzer_app', 'analyzer_worker')"
    ).fetchall()
    assert rows == [(False,) * 4] * 2


def test_the_audit_log_cannot_be_rewritten(asha, shop):
    with new_session(app_engine(), organisation_id=uuid.UUID(shop)) as session:
        for statement in ("delete from audit_log", "update audit_log set action = 'x'"):
            with pytest.raises(DBAPIError, match="permission denied"):
                session.execute(text(statement))
            session.rollback()
