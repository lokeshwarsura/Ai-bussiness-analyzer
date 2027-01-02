"""`/status` is for whoever keeps the service running: does the worker still work?"""

import pytest

from app import worker
from app.core.jobs import run_all
from tests.helpers import API, check_body, sales_csv


@pytest.fixture
def quiet(owner_sql):
    owner_sql.execute("delete from worker_beat")


def status(client) -> tuple[int, dict]:
    response = client.get(f"{API}/status")
    return response.status_code, response.json()


def ask_for_a_check(person, company: str) -> None:
    upload = person.upload(company, "sales", sales_csv("A1,1,TEA,2026-01-05,1,100"))
    path = f"/organisations/{company}/uploads/{upload['id']}/check"
    person.send("POST", path, json=check_body(upload))


def wait(owner_sql, minutes: int) -> None:
    """Makes every job look as if it was put in the queue that long ago."""
    owner_sql.execute("update job set created_at = now() - make_interval(mins => %s)", (minutes,))


def test_a_worker_that_never_started_is_noticed(client, quiet):
    assert status(client) == (503, {"status": "worker_silent"})


def test_all_is_well_while_the_worker_beats(client, quiet):
    worker.beat()
    assert status(client) == (200, {"status": "ok"})


def test_a_worker_that_went_silent_is_noticed(client, quiet, owner_sql):
    worker.beat()
    owner_sql.execute("update worker_beat set beat_at = now() - interval '3 minutes'")
    assert status(client) == (503, {"status": "worker_silent"})
    worker.beat()
    assert status(client)[0] == 200


def test_a_queue_that_does_not_move_is_noticed(client, quiet, asha, shop, owner_sql):
    worker.beat()
    ask_for_a_check(asha, shop)
    wait(owner_sql, 5)
    assert status(client)[0] == 200  # another import may take that long
    wait(owner_sql, 20)
    assert status(client) == (503, {"status": "queue_stuck"})
    run_all()
    assert status(client)[0] == 200


def test_a_job_that_is_being_worked_on_does_not_wait(client, quiet, asha, shop, owner_sql):
    worker.beat()
    ask_for_a_check(asha, shop)
    wait(owner_sql, 20)
    owner_sql.execute("update job set attempts = 1")
    assert status(client)[0] == 200


def test_the_restricted_roles_learn_nothing_else(owner_sql):
    """The function sees the queue of every company, so it must give away only a number."""
    rights = owner_sql.execute(
        "select has_function_privilege('analyzer_app', 'oldest_wait()', 'execute'),"
        " has_function_privilege('analyzer_worker', 'oldest_wait()', 'execute'),"
        " has_function_privilege('public', 'oldest_wait()', 'execute'),"
        " has_table_privilege('analyzer_app', 'worker_beat', 'insert, update, delete'),"
        " has_function_privilege('analyzer_app', 'done_by_me(text, interval)', 'execute'),"
        " has_function_privilege('public', 'done_by_me(text, interval)', 'execute')"
    ).fetchone()
    assert rights == (True, False, False, False, True, False)
