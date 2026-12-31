"""Limits that keep one person from filling the server, or from running up its costs."""

import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import app_engine, new_session, worker_session
from app.imports import reading, routes
from tests.helpers import sales_csv

FILE = sales_csv("A1,1,TEA,2026-01-05,1,100")


@pytest.fixture
def limit(monkeypatch):
    return lambda name, value: monkeypatch.setattr(get_settings(), name, value)


def test_discarding_files_does_not_allow_more_uploads(asha, shop, limit):
    limit("max_uploads_per_hour", 2)
    for _ in range(2):
        file = asha.upload(shop, "sales", FILE)
        asha.send("DELETE", f"/organisations/{shop}/uploads/{file['id']}", 204)
    asha.upload(shop, "sales", FILE, status=429)
    # Another company has its own limit.
    asha.upload(asha.create_company("Second"), "sales", FILE)


def test_the_activity_shows_who_added_and_discarded_a_file(asha, shop):
    file = asha.upload(shop, "sales", FILE, filename="march.csv")
    asha.send("DELETE", f"/organisations/{shop}/uploads/{file['id']}", 204)
    discarded, added = asha.get(f"/organisations/{shop}/activity")[:2]
    assert (added["action"], added["detail"]["filename"]) == ("file_added", "march.csv")
    assert (discarded["action"], discarded["detail"]["filename"]) == ("file_discarded", "march.csv")
    assert added["email"] == discarded["email"] == asha.email


def test_a_person_can_own_only_so_many_companies(asha, ben, shop, limit):
    limit("max_companies_per_person", 2)
    asha.create_company("Second")
    asha.send("POST", "/demo-company", 201)  # does not count
    body = {
        "name": "Third",
        "currency": "INR",
        "timezone": "Asia/Kolkata",
        "financial_year_start_month": 4,
    }
    refused = asha.send("POST", "/organisations", 409, json=body)
    assert refused["detail"] == "You own 2 companies, which is the most. Delete one first."
    # Being a member of somebody else's company does not count.
    ben.create_company("Ben's Shop")
    asha.add_member(shop, ben, "analyst")
    ben.create_company("Ben's second")


def test_the_files_of_a_company_have_a_limit(asha, shop, limit):
    limit("max_company_bytes", len(FILE) * 2)
    first = asha.upload(shop, "sales", FILE)
    asha.upload(shop, "sales", FILE)
    refused = asha.upload(shop, "sales", FILE, status=413)
    assert "of files, which is the most for one company" in refused["detail"]
    asha.send("DELETE", f"/organisations/{shop}/uploads/{first['id']}", 204)
    asha.upload(shop, "sales", FILE)


def test_only_a_few_files_are_read_at_once(asha, shop, monkeypatch):
    """Each one is held in memory while it is read."""
    monkeypatch.setattr(reading, "PATIENCE", 0.01)
    places = reading.places()
    for _ in range(get_settings().uploads_at_once):
        assert places.acquire(blocking=False)
    try:
        refused = asha.upload(shop, "sales", FILE, status=503)
        assert "Try again in a moment" in refused["detail"]
    finally:
        for _ in range(get_settings().uploads_at_once):
            places.release()
    asha.upload(shop, "sales", FILE)


def test_no_query_can_run_for_ever(asha, limit):
    limit("query_seconds", 1)
    with new_session(app_engine()) as session, pytest.raises(DBAPIError, match="timeout"):
        session.execute(text("select pg_sleep(5)"))
    with worker_session() as session:
        assert session.scalar(text("show statement_timeout")) == "15min"


def test_a_query_that_takes_too_long_is_explained(asha, shop, monkeypatch, limit):
    limit("query_seconds", 1)

    def slow(db, *_):
        db.execute(text("select pg_sleep(5)"))

    monkeypatch.setattr("app.metrics.routes.attention", slow)
    asha.import_file(shop, "sales", FILE)
    refused = asha.get(f"/organisations/{shop}/metrics/attention", 503)
    assert refused["detail"] == "This took too long. Choose a shorter period, or try again later."


def test_files_that_arrive_together_share_the_limit(asha, shop, limit, monkeypatch):
    limit("max_company_bytes", len(FILE) * 2)
    make = routes.create_upload

    def slow(*args):
        time.sleep(0.3)
        return make(*args)

    monkeypatch.setattr(routes, "create_upload", slow)

    def send(_) -> int:
        file = {"file": ("sales.csv", FILE.encode())}
        path = f"/organisations/{shop}/uploads"
        return asha.request("POST", path, data={"dataset": "sales"}, files=file).status_code

    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(send, range(4))) == [201, 201, 413, 413]


def test_everything_that_fills_the_memory_waits_for_its_turn(asha, shop, monkeypatch):
    file = asha.upload(shop, "sales", FILE)
    monkeypatch.setattr(reading, "PATIENCE", 0.01)
    layout = {"dataset": "sales", "sheet": None, "heading_row": 1}
    asks = (
        ("POST", f"uploads/{file['id']}/layout", {"json": layout}),
        ("GET", "export", {}),
    )
    places = reading.places()
    for _ in range(get_settings().uploads_at_once):
        assert places.acquire(blocking=False)
    try:
        for method, path, body in asks:
            asha.send(method, f"/organisations/{shop}/{path}", 503, **body)
    finally:
        for _ in range(get_settings().uploads_at_once):
            places.release()
    for method, path, body in asks:
        assert asha.request(method, f"/organisations/{shop}/{path}", **body).status_code == 200


def test_deleting_and_starting_again_does_not_reset_the_limits(asha, ben, shop, limit):
    limit("max_new_companies_per_day", 3)
    limit("max_invitations_per_hour", 1)

    def invite(person, company: str, status: int) -> None:
        body = {"email": "carl@example.com", "role": "viewer"}
        person.send("POST", f"/organisations/{company}/invitations", status, json=body)

    def delete(company: str, name: str) -> None:
        body = {"confirm_name": name}
        asha.send("POST", f"/organisations/{company}/delete", 204, json=body)

    invite(asha, shop, 201)
    delete(shop, "Asha's Shop")
    second = asha.create_company("Second")
    invite(asha, second, 429)
    delete(second, "Second")
    asha.create_company("Third")
    refused = asha.send("POST", "/demo-company", 429)
    assert refused["detail"] == "You made 3 companies today, which is the most. Try again tomorrow."
    # Somebody else has their own limits.
    invite(ben, ben.create_company("Ben's Shop"), 201)


def test_a_large_company_can_be_deleted(asha, shop, limit, owner_sql):
    """It may take longer than a question."""
    limit("query_seconds", 1)
    owner_sql.execute(
        "create function wait_a_little() returns trigger language plpgsql as"
        " $$ begin perform pg_sleep(1.5); return old; end $$;"
        "create trigger wait_a_little before delete on organisation"
        " for each row execute function wait_a_little()"
    )
    try:
        body = {"confirm_name": "Asha's Shop"}
        asha.send("POST", f"/organisations/{shop}/delete", 204, json=body)
    finally:
        owner_sql.execute("drop function wait_a_little() cascade")
