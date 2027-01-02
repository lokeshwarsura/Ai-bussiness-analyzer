"""Answers that are kept until the data changes. An outdated figure must never be shown."""

import re

import pytest

from app.metrics import remembered, routes
from tests.helpers import Person, sales_csv

FIRST = sales_csv("A1,1,TEA,2026-01-05,1,100")
SECOND = sales_csv("A2,1,TEA,2026-01-06,1,40")

QUESTIONS = (
    "metrics/summary",
    "metrics/over-time",
    "metrics/breakdown/product",
    "metrics/filters",
    "metrics/orders",
    "metrics/attention",
    "metrics/marketing/summary",
    "metrics/marketing/channels",
    "customers/summary",
    "customers/segments",
    "customers/list",
    "customers/lapsing",
    "customers/cohorts",
    "customers/churn",
    "analyses/pairs",
)


def calculated_at(person: Person, company: str, **chosen) -> str:
    return person.figures(company, **chosen)["revenue"]["provenance"]["calculated_at"]


def _without_time(answer: str) -> str:
    return re.sub(r'"calculated_at":"[^"]+"', "", answer)


def test_the_same_question_is_calculated_once(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    first = calculated_at(asha, shop)
    assert calculated_at(asha, shop) == first
    # The same dates chosen in another way are the same question, and other dates are not.
    day = "2026-01-05"
    assert calculated_at(asha, shop, preset="custom", start=day, end=day) == first
    assert calculated_at(asha, shop, preset="custom", start="2026-01-01", end=day) != first


@pytest.mark.parametrize("question", QUESTIONS)
def test_a_kept_answer_is_the_same_answer(asha, shop, question):
    asha.import_file(shop, "sales", FIRST)
    path = f"/organisations/{shop}/{question}"
    new, kept = (asha.request("GET", path) for _ in range(2))
    assert remembered.MEMORY.size > 0
    remembered.MEMORY.clear()
    again = asha.request("GET", path)
    assert new.status_code == kept.status_code == again.status_code == 200
    assert new.content == kept.content
    assert new.headers["content-type"] == kept.headers["content-type"] == "application/json"
    assert _without_time(again.text) == _without_time(new.text)


def test_an_import_and_its_undoing_change_the_figures_at_once(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    assert asha.revenue(shop) == "100"
    second = asha.import_file(shop, "sales", SECOND)
    assert asha.revenue(shop) == "140"
    asha.undo(shop, second)
    assert asha.revenue(shop) == "100"


def test_every_filter_has_its_own_answer(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    assert asha.revenue(shop) == "100"
    assert asha.revenue(shop, product="COFFEE") != "100"
    assert asha.revenue(shop, product="TEA") == "100"
    listed = [
        asha.get(f"/organisations/{shop}/metrics/orders", limit=1, offset=offset)["orders"]
        for offset in (0, 1)
    ]
    assert [len(orders) for orders in listed] == [1, 0]


def test_companies_never_share_an_answer(asha, ben, shop):
    other = ben.create_company("Ben's Shop")
    asha.import_file(shop, "sales", FIRST)
    ben.import_file(other, "sales", SECOND)
    for _ in range(2):
        assert (asha.revenue(shop), ben.revenue(other)) == ("100", "40")
    # What is kept is only for members, like what is calculated.
    ben.get(f"/organisations/{shop}/metrics/summary", 404)


def test_a_changed_setting_changes_the_answer(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    before = calculated_at(asha, shop)
    company = asha.get(f"/organisations/{shop}")
    body = {key: company[key] for key in ("name", "currency", "timezone")}
    asha.send("PUT", f"/organisations/{shop}", json={**body, "financial_year_start_month": 7})
    assert calculated_at(asha, shop) != before


def test_an_answer_that_was_overtaken_by_an_import_is_not_found_again(asha, shop, monkeypatch):
    """The import ends while the figures are calculated, and is undone again."""
    same_day = sales_csv("A2,1,TEA,2026-01-05,1,40")
    asha.import_file(shop, "sales", FIRST)
    calculate, overtaken = routes.sales.summary, []

    def slow(*args):
        if not overtaken:
            overtaken.append(asha.import_file(shop, "sales", same_day))
        figures = calculate(*args)
        if len(overtaken) == 1:
            overtaken.append(asha.undo(shop, overtaken[0]))
        return figures

    monkeypatch.setattr(routes.sales, "summary", slow)
    assert asha.revenue(shop) == "140"
    assert len(overtaken) == 2
    assert asha.revenue(shop) == "100"


def test_a_refusal_is_not_kept(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    remembered.MEMORY.clear()
    asha.get(f"/organisations/{shop}/metrics/summary", 422, preset="custom")
    assert remembered.MEMORY.size == 0


def test_a_deleted_company_leaves_nothing_in_memory(asha, shop):
    asha.import_file(shop, "sales", FIRST)
    other = asha.create_company("Second")
    asha.import_file(other, "sales", SECOND)
    assert (asha.revenue(shop), asha.revenue(other)) == ("100", "40")
    asha.send("POST", f"/organisations/{shop}/delete", 204, json={"confirm_name": "Asha's Shop"})
    assert {str(key[0]) for key in remembered.MEMORY.kept} == {other}


def test_the_memory_has_a_limit_and_an_age(monkeypatch):
    now = [0.0]
    monkeypatch.setattr(remembered, "monotonic", lambda: now[0])
    memory = remembered.Memory(limit=3 * (remembered.OVERHEAD + 10), age=60)
    for name in "abc":
        memory.keep((name,), b"0123456789")
    assert memory.find(("a",)) == b"0123456789"  # now the last one that was asked for
    memory.keep(("d",), b"0123456789")
    assert [key[0] for key in memory.kept] == ["c", "a", "d"]
    memory.keep(("d",), b"")  # replaces, and is not counted twice
    assert memory.size == 3 * remembered.OVERHEAD + 20
    memory.keep(("large",), bytes(10_000))
    assert memory.find(("large",)) is None
    now[0] = 61
    assert memory.find(("a",)) is None
    memory.clear()
    assert (memory.size, len(memory.kept)) == (0, 0)
