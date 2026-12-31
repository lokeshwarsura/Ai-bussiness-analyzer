"""Limits that keep one person from filling the server, or from running up its costs."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.core.config import get_settings
from app.core.db import app_engine, new_session, worker_session
from app.imports import routes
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
    monkeypatch.setattr(routes, "PATIENCE", 0.01)
    places = routes.reading()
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
