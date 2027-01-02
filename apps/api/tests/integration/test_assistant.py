"""Turning the assistant on, asking, and what happens when something goes wrong."""

import threading
import uuid

import httpx2
import pytest
from pydantic import SecretStr
from sqlalchemy import text

from app.assistant.claude import Claude
from app.assistant.conversation import MOST_REQUESTS, TRIES
from app.assistant.gemini import Gemini
from app.assistant.provider import connection
from app.assistant.routes import KEPT
from app.core import jobs
from app.core.config import get_settings
from app.core.jobs import run_all, run_next
from tests.helpers import check_body, sales_csv
from tests.provider import (
    SIGNATURE,
    THINKING,
    answer_text,
    connect,
    error,
    refused,
    stop,
    use,
)

HELLO = "I can tell you about your sales."


@pytest.fixture(params=["google", "anthropic"])
def provider(monkeypatch, request):
    """Both have to behave in the same way."""
    return connect(monkeypatch, request.param)


@pytest.fixture
def claude(monkeypatch):
    return connect(monkeypatch, "anthropic")


@pytest.fixture
def gemini(monkeypatch):
    return connect(monkeypatch, "google")


BUSY = httpx2.Response(503, json={})


@pytest.fixture
def sales(asha, shop) -> str:
    rows = [f"A{day},1,TEA,2026-03-{day:02},1,100" for day in range(1, 11)]
    asha.import_file(shop, "sales", sales_csv(*rows))
    return shop


@pytest.fixture
def sold(asha, sales, request) -> str:
    """With the assistant on, for the provider of the test."""
    for name in ("provider", "claude", "gemini"):
        if name in request.fixturenames:
            request.getfixturevalue(name)
    switch(asha, sales)
    return sales


def switch(person, company, on=True, status=200):
    return person.send("PUT", f"/organisations/{company}/assistant", status, json={"on": on})


def ask(person, company, question="How are we doing?", status=201):
    path = f"/organisations/{company}/assistant/questions"
    return person.send("POST", path, status, json={"question": question})


def state(person, company) -> dict:
    return person.get(f"/organisations/{company}/assistant")


def last(person, company) -> dict:
    return state(person, company)["questions"][-1]


def answered(person, company, question="How are we doing?") -> dict:
    ask(person, company, question)
    run_all()
    return last(person, company)


# --- On and off ---------------------------------------------------------------


def test_it_is_off_until_an_owner_turns_it_on(asha, shop, provider):
    found = state(asha, shop)
    assert (found["on"], found["set_up"], found["questions"]) == (False, True, [])
    assert "owner can turn it on" in ask(asha, shop, status=409)["detail"]
    assert switch(asha, shop)["on"] is True
    provider.says(HELLO)
    assert answered(asha, shop)["status"] == "answered"
    assert switch(asha, shop, on=False)["on"] is False
    ask(asha, shop, status=409)


def test_only_an_owner_can_turn_it_on(asha, ben, shop, provider):
    asha.add_member(shop, ben, "analyst")
    switch(ben, shop, status=403)
    assert state(ben, shop)["on"] is False


def test_turning_it_on_and_off_is_in_the_activity(asha, shop, provider):
    switch(asha, shop)
    switch(asha, shop)  # no change, so nothing to write down
    switch(asha, shop, on=False)
    actions = [item["action"] for item in asha.get(f"/organisations/{shop}/activity")]
    assert actions[:2] == ["assistant_off", "assistant_on"]
    assert actions.count("assistant_on") == 1


def test_without_a_key_it_is_not_set_up(asha, sold):
    assert state(asha, sold)["set_up"] is False
    assert "not set up" in ask(asha, sold, status=409)["detail"]


@pytest.mark.parametrize("name", ["gemini_api_key", "anthropic_api_key"])
def test_a_key_that_is_only_an_empty_line(monkeypatch, name):
    monkeypatch.setenv(name.upper(), " ")
    assert getattr(type(get_settings())(), name) is None


def test_the_screen_knows_who_gets_the_figures(asha, shop, monkeypatch):
    def who():
        found = state(asha, shop)
        return found["set_up"], found["provider"], found["free"], found["model"]

    assert who() == (False, "google", True, "gemini-3.8-flash")
    connect(monkeypatch, "anthropic")
    assert who() == (True, "anthropic", False, "claude-opus-5-6")
    connect(monkeypatch, "google")  # with both keys, it is Gemini
    assert who() == (True, "google", True, "gemini-3.8-flash")
    monkeypatch.setattr(get_settings(), "gemini_paid", True)
    assert who() == (True, "google", False, "gemini-3.8-flash")


def test_the_screen_knows_which_models_can_step_in(asha, shop, monkeypatch):
    settings = get_settings()
    assert state(asha, shop)["backup_models"] == ["gemini-3.5-flash-lite", "gemini-3.6-flash"]
    monkeypatch.setattr(settings, "gemini_backup_models", " gemini-x , gemini-3.8-flash,, gemini-x")
    assert state(asha, shop)["backup_models"] == ["gemini-x"]
    monkeypatch.setattr(settings, "gemini_backup_models", "")
    assert state(asha, shop)["backup_models"] == []
    connect(monkeypatch, "anthropic")
    assert state(asha, shop)["backup_models"] == []


def test_an_owner_agrees_to_one_provider_only(asha, sold, monkeypatch):
    """Whoever said yes to one company did not say yes to another, or to other terms."""
    connect(monkeypatch, "anthropic")
    assert switch(asha, sold)["on"] is True
    provider = connect(monkeypatch, "google")
    found = state(asha, sold)
    assert (found["on"], found["agreed_before"]) == (False, True)
    ask(asha, sold, status=409)
    found = switch(asha, sold)
    assert (found["on"], found["agreed_before"]) == (True, False)
    provider.says(HELLO)
    assert answered(asha, sold)["status"] == "answered"
    monkeypatch.setattr(get_settings(), "gemini_paid", True)
    assert state(asha, sold)["on"] is False
    monkeypatch.setattr(get_settings(), "gemini_paid", False)
    assert state(asha, sold)["on"] is True


def test_turned_off_while_a_question_waits(asha, sold, provider):
    ask(asha, sold)
    switch(asha, sold, on=False)
    run_all()
    found = last(asha, sold)
    assert (found["status"], found["answer"]) == ("failed", None)
    assert "turned off" in found["failure"]
    assert provider.requests == []


def test_turned_off_while_it_is_being_answered(asha, sold, provider):
    provider.says(use("sales_figures"), HELLO)
    provider.before = lambda: switch(asha, sold, on=False)
    ask(asha, sold)
    run_all()
    assert "turned off" in last(asha, sold)["failure"]
    assert len(provider.requests) == 1


# --- Asking -------------------------------------------------------------------


def test_viewers_can_ask_and_see_only_their_own_questions(asha, ben, sold, provider):
    asha.add_member(sold, ben, "viewer")
    provider.says(HELLO, HELLO)
    answered(asha, sold, "What does Asha want to know?")
    answered(ben, sold, "What does Ben want to know?")
    assert [item["question"] for item in state(ben, sold)["questions"]] == [
        "What does Ben want to know?"
    ]
    assert "Asha" not in provider.given().text
    ben.send("DELETE", f"/organisations/{sold}/assistant/questions", 204)
    assert state(ben, sold)["questions"] == []
    assert len(state(asha, sold)["questions"]) == 1


@pytest.mark.parametrize("question", ["", "   ", "x" * 1001])
def test_a_question_has_a_length(asha, sold, provider, question):
    ask(asha, sold, question, 422)


def test_one_question_at_a_time(asha, ben, sold, provider):
    asha.add_member(sold, ben, "viewer")
    ask(asha, sold)
    assert "Wait for the answer" in ask(asha, sold, status=409)["detail"]
    ask(ben, sold)  # somebody else does not have to wait
    assert len(state(asha, sold)["questions"]) == 1


def test_questions_in_an_hour_are_limited(asha, sold, provider, monkeypatch):
    monkeypatch.setattr(get_settings(), "max_questions_per_hour", 2)
    for _ in range(2):
        provider.says(HELLO)
        answered(asha, sold)
        # Deleting them does not give them back.
        asha.send("DELETE", f"/organisations/{sold}/assistant/questions", 204)
    ask(asha, sold, status=429)


def test_old_questions_are_dropped(asha, sold, provider, monkeypatch):
    monkeypatch.setattr("app.assistant.routes.KEPT", 2)
    assert KEPT > 2
    for number in "abc":
        provider.says(HELLO)
        answered(asha, sold, f"Question {number}")
    assert [item["question"] for item in state(asha, sold)["questions"]] == [
        "Question b",
        "Question c",
    ]


def test_starting_again_while_it_is_being_answered(asha, sold, provider):
    provider.says(use("sales_figures"), HELLO)
    provider.before = lambda: asha.send("DELETE", f"/organisations/{sold}/assistant/questions", 204)
    ask(asha, sold)
    run_all()
    assert state(asha, sold)["questions"] == []
    assert len(provider.requests) == 1  # nothing more is sent


def test_the_questions_of_somebody_who_leaves_are_deleted(asha, ben, sold, provider, owner_sql):
    asha.add_member(sold, ben, "viewer")
    provider.says(HELLO)
    answered(ben, sold)
    asha.send("DELETE", f"/organisations/{sold}/members/{ben.id}", 204)
    assert owner_sql.execute("select count(*) from question").fetchone() == (0,)


def test_a_follow_up_brings_the_earlier_questions(asha, sold, provider):
    provider.says(
        use("sales_figures", period="all"), lambda got: f"You sold {got.figure('Revenue')}."
    )
    answered(asha, sold, "How much did we sell?")
    provider.says(httpx2.Response(400, json={}))
    answered(asha, sold, "This one has no answer")
    provider.says(HELLO)
    answered(asha, sold, "And in {f1}?")
    [message] = provider.texts(provider.requests[0])
    assert "Question: How much did we sell?\nAnswer: You sold ₹1,000.00." in message
    assert "This one has no answer" not in message
    assert message.endswith("<question>\nAnd in {f1}?\n</question>")


def test_a_value_from_an_earlier_answer_cannot_be_repeated(asha, sold, provider):
    provider.says(
        use("sales_figures", period="all"), lambda got: f"You sold {got.figure('Revenue')}."
    )
    answered(asha, sold)
    provider.says(*["As I said, ₹1,000.00."] * TRIES)
    assert answered(asha, sold)["status"] == "rejected"


# --- What is sent -------------------------------------------------------------


def test_the_shape_of_a_request_to_anthropic(asha, sold, claude):
    claude.says(use("sales_figures"), HELLO)
    answered(asha, sold)
    first, second = claude.requests
    assert first["model"] == "claude-opus-5-6"
    assert first["fallbacks"] == "default"
    assert claude.headers[0]["anthropic-beta"] == "server-side-fallback-2026-07-01"
    assert first["output_config"] == {"effort": "medium"}
    assert not {"thinking", "temperature", "tool_choice", "metadata"} & set(first)
    assert set(first["tools"][0]) == {"name", "description", "input_schema"}
    # What does not change comes first and is kept by the provider for reuse.
    assert first["system"][0]["cache_control"] == {"type": "ephemeral"}
    # The model's own reply goes back as it came.
    assert second["messages"][0] == first["messages"][0]
    reply = second["messages"][1]
    assert reply["role"] == "assistant" and reply["content"][0] == THINKING
    [result] = second["messages"][2]["content"]
    assert result["tool_use_id"] == reply["content"][1]["id"]


def test_the_shape_of_a_request_to_google(asha, sold, gemini):
    gemini.says(use("sales_figures"), HELLO)
    answered(asha, sold)
    first, second = gemini.requests
    assert gemini.addresses[0] == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.8-flash:generateContent"
    )
    # An address can end up in a log, so the key is not in it.
    assert gemini.headers[0]["x-goog-api-key"] == "not-a-real-key"
    assert first["store"] is False
    assert first["generationConfig"]["thinkingConfig"] == {"thinkingLevel": "MEDIUM"}
    [tools] = first["tools"]
    assert set(tools["functionDeclarations"][0]) == {"name", "description", "parametersJsonSchema"}
    # The model's own reply goes back as it came, with its signature.
    assert second["contents"][0] == first["contents"][0]
    reply = second["contents"][1]
    assert reply["role"] == "model" and reply["parts"][0]["thoughtSignature"] == SIGNATURE
    [part] = second["contents"][2]["parts"]
    assert part["functionResponse"]["id"] == reply["parts"][0]["functionCall"]["id"]
    assert part["functionResponse"]["name"] == "sales_figures"


def test_what_stays_the_same_says_nothing_about_the_company(asha, sold, provider):
    provider.says(use("sales_figures"), HELLO)
    answered(asha, sold)
    first, second = provider.requests
    assert provider.system(first) == provider.system(second)
    assert first["tools"] == second["tools"]
    assert "₹1,000" not in provider.system(first) and "Asha" not in provider.system(first)


def test_all_results_of_one_reply_go_back_together(asha, sold, provider):
    provider.says([use("sales_figures"), use("nonsense"), use("customers")], HELLO)
    answered(asha, sold)
    results = provider.results(provider.requests[1])
    assert [failed for _, failed in results] == [False, True, False]


# --- When something goes wrong ------------------------------------------------


@pytest.mark.parametrize(
    ("turn", "requests", "words"),
    [
        (error(429, "rate_limit_error"), 3, "busy"),
        (error(529, "overloaded_error"), 3, "busy"),
        (error(500, "api_error"), 3, "busy"),
        (httpx2.ConnectError("no route"), 3, "could not be reached"),
        # The same again would not help, or take too long.
        (error(401, "authentication_error"), 1, "key"),
        (error(403, "permission_error"), 1, "key"),
        (error(400, "invalid_request_error"), 1, "did not accept the request"),
        (error(404, "not_found_error"), 1, "did not accept the request"),
        (httpx2.ReadTimeout("slow"), 1, "too long"),
        (stop("refusal"), 1, "declined"),
        (stop("max_tokens", "You sold"), 1, "too long"),
        (stop("model_context_window_exceeded", "You"), 1, "too long"),
        (stop("something_new", "You sold"), 3, "could not be read"),
        ("", 3, "could not be read"),
    ],
)
def test_a_failure_at_anthropic_says_what_to_do(asha, sold, claude, turn, requests, words):
    fails(asha, sold, claude, turn, requests, words)


PER_DAY = {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}
PER_MINUTE = {"violations": [{"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}]}


@pytest.mark.parametrize(
    ("turn", "requests", "words"),
    [
        (refused(429, "RESOURCE_EXHAUSTED", PER_MINUTE), 3, "busy"),
        (refused(500, "INTERNAL"), 3, "busy"),
        (refused(503, "UNAVAILABLE"), 3, "busy"),
        (httpx2.ConnectError("no route"), 3, "could not be reached"),
        (httpx2.Response(200, text="<html>"), 3, "could not be read"),
        (stop("MALFORMED_FUNCTION_CALL"), 3, "could not be read"),
        ("", 3, "could not be read"),
        # The same again would not help, or take too long.
        (refused(429, "RESOURCE_EXHAUSTED", PER_DAY), 1, "no more requests today"),
        (refused(429, "RESOURCE_EXHAUSTED", PER_MINUTE, {"retryDelay": "3600s"}), 1, "busy"),
        (refused(400, "INVALID_ARGUMENT", {"reason": "API_KEY_INVALID"}), 1, "key"),
        (refused(401, "UNAUTHENTICATED"), 1, "key"),
        (refused(402, "PAYMENT_REQUIRED"), 1, "key"),
        (refused(403, "PERMISSION_DENIED"), 1, "key"),
        (refused(400, "INVALID_ARGUMENT"), 1, "did not accept the request"),
        (refused(404, "NOT_FOUND"), 1, "did not accept the request"),
        (refused(504, "DEADLINE_EXCEEDED"), 1, "too long"),
        (httpx2.ReadTimeout("slow"), 1, "too long"),
        (stop("SAFETY"), 1, "declined"),
        (httpx2.Response(200, json={"promptFeedback": {"blockReason": "OTHER"}}), 1, "declined"),
        (stop("MAX_TOKENS", "You sold"), 1, "too long"),
    ],
)
def test_a_failure_at_google_says_what_to_do(asha, sold, gemini, turn, requests, words):
    fails(asha, sold, gemini, turn, requests, words)


def fails(asha, sold, provider, turn, requests, words):
    provider.says(*[turn] * 5)
    found = answered(asha, sold)
    assert len(provider.requests) == requests
    assert (found["status"], found["answer"]) == ("failed", None)
    assert words in found["failure"]
    assert "provider's own words" not in found["failure"]
    provider.says(HELLO)
    assert answered(asha, sold)["status"] == "answered"


def test_it_waits_as_long_as_google_asks_for(asha, sold, gemini, monkeypatch):
    slept = []
    monkeypatch.setattr("app.assistant.conversation.time.sleep", slept.append)
    gemini.says(refused(429, "RESOURCE_EXHAUSTED", PER_MINUTE, {"retryDelay": "37s"}), HELLO)
    assert answered(asha, sold)["status"] == "answered"
    assert 37 in slept


def test_another_model_answers_at_once_when_the_first_is_busy(asha, sold, monkeypatch):
    slept = []
    monkeypatch.setattr("app.assistant.conversation.time.sleep", slept.append)
    gemini = connect(monkeypatch, "google", ["gemini-small"])
    gemini.says(use("sales_figures"), BUSY, HELLO)
    switch(asha, sold)
    assert answer_text(answered(asha, sold)) == HELLO
    assert ["gemini-small" in address for address in gemini.addresses] == [False, False, True]
    assert slept == []
    first, second = gemini.requests[1:]
    assert first == second  # the other model gets the look-ups so far as they were


def test_another_model_gets_nothing_after_it_was_turned_off(asha, sold, monkeypatch):
    gemini = connect(monkeypatch, "google", ["gemini-small"])
    switch(asha, sold)
    gemini.says(BUSY, HELLO)
    gemini.before = lambda: switch(asha, sold, on=False)
    ask(asha, sold)
    run_all()
    assert "turned off" in last(asha, sold)["failure"]
    assert len(gemini.requests) == 1


def test_every_model_is_busy(asha, sold, monkeypatch):
    gemini = connect(monkeypatch, "google", ["gemini-small"])
    switch(asha, sold)
    gemini.says(*[BUSY] * 9)
    assert "busy" in answered(asha, sold)["failure"]
    assert len(gemini.requests) == 4  # both at once, and one after each pause


def test_thoughts_are_not_part_of_the_answer(asha, sold, gemini):
    parts = [{"text": "I wonder.", "thought": True}, {"text": HELLO}]
    reply = {"candidates": [{"content": {"parts": parts}, "finishReason": "STOP"}]}
    gemini.says(httpx2.Response(200, json=reply))
    assert answer_text(answered(asha, sold)) == HELLO


def test_a_busy_provider_is_asked_again(asha, sold, provider):
    provider.says(BUSY, httpx2.ConnectError("no route"), HELLO)
    assert answered(asha, sold)["status"] == "answered"


def test_nothing_is_sent_again_after_it_was_turned_off(asha, sold, provider):
    provider.says(BUSY, HELLO)
    provider.before = lambda: switch(asha, sold, on=False)
    ask(asha, sold)
    run_all()
    assert "turned off" in last(asha, sold)["failure"]
    assert len(provider.requests) == 1


def test_no_reply_can_take_longer_than_the_time_that_is_left(asha, sold, provider, monkeypatch):
    monkeypatch.setattr("app.assistant.conversation.SECONDS", 40)
    provider.says(use("sales_figures"), HELLO)
    assert answered(asha, sold)["status"] == "answered"
    first, second = provider.patience
    assert 0 < second < first <= 40


def test_an_import_while_it_is_answered(asha, sold, provider):
    """Its figures would be from two different states of the data."""
    provider.says(use("sales_figures"), HELLO)
    provider.before = lambda: (
        len(provider.requests) == 1
        and asha.import_file(sold, "sales", sales_csv("B1,1,TEA,2026-03-11,1,100"))
    )
    found = answered(asha, sold)
    assert (found["status"], found["answer"]) == ("failed", None)
    assert "Your data changed" in found["failure"]


def test_a_model_that_never_answers(asha, sold, provider):
    provider.says(*[use("sales_figures")] * (MOST_REQUESTS + 5))
    found = answered(asha, sold)
    assert (found["status"], len(provider.requests)) == ("failed", MOST_REQUESTS)
    assert "too long" in found["failure"]


def test_time_runs_out(asha, sold, provider, monkeypatch):
    monkeypatch.setattr("app.assistant.conversation.SECONDS", 0)
    provider.says(HELLO)
    assert "too long" in answered(asha, sold)["failure"]


def test_too_many_look_ups_in_one_reply(asha, sold, provider):
    provider.says([use("forecast")] * 30, HELLO)
    assert answered(asha, sold)["status"] == "answered"
    results = provider.results(provider.requests[1])
    assert [failed for _, failed in results].count(False) == 20


def test_a_mistake_of_ours_is_not_left_waiting(asha, sold, provider, monkeypatch):
    def broken(*_):
        raise RuntimeError("a bug")

    monkeypatch.setattr("app.assistant.conversation.look_up", broken)
    provider.says(use("sales_figures"))
    found = answered(asha, sold)
    assert found["status"] == "failed"
    assert "Something went wrong on our side" in found["failure"]


def test_the_provider_is_not_named_with_its_own_errors_in_the_log(asha, sold, provider, caplog):
    provider.says(use("sales_figures"), "Your revenue is 5 crore.", HELLO)
    answered(asha, sold, "What does Meera earn?")
    assert "Meera" not in caplog.text and "crore" not in caplog.text


# --- The lane -----------------------------------------------------------------


def test_a_question_does_not_wait_for_other_work(asha, sold, provider, monkeypatch):
    upload = asha.upload(sold, "sales", sales_csv("B1,1,TEA,2026-03-11,1,100"))
    path = f"/organisations/{sold}/uploads/{upload['id']}"
    body = check_body(upload)
    asha.send("POST", f"{path}/check", json=body)
    provider.says(HELLO)
    ask(asha, sold)
    assert run_next("assistant") is True
    assert last(asha, sold)["status"] == "answered"
    assert asha.get(path)["status"] == "checking"
    assert run_next("assistant") is False
    assert run_next() is True
    assert asha.get(path)["status"] == "ready"


def test_threads_do_not_take_the_same_question(asha, ben, sold, provider, owner_sql):
    asha.add_member(sold, ben, "viewer")
    provider.says(HELLO, HELLO)
    ask(asha, sold)
    ask(ben, sold)
    threads = [threading.Thread(target=run_next, args=("assistant",)) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    tries = owner_sql.execute("select attempts from job where kind = 'answer_question'").fetchall()
    assert tries == [(1,), (1,)]
    assert last(asha, sold)["status"] == last(ben, sold)["status"] == "answered"


def open_transactions(owner_sql) -> int:
    return owner_sql.execute(
        "select count(*) from pg_stat_activity where datname = current_database()"
        " and usename = 'analyzer_worker' and state like 'idle in transaction%'"
    ).fetchone()[0]


def test_no_transaction_is_open_while_the_model_writes(asha, sold, provider, owner_sql):
    seen = []

    def look(_):
        seen.append((open_transactions(owner_sql), run_next("assistant")))
        return HELLO

    provider.says(use("sales_figures"), look)
    assert answer_text(answered(asha, sold)) == HELLO
    assert seen == [(0, False)]  # and nobody else takes the question meanwhile
    assert owner_sql.execute(
        "select attempts, status from job where kind = 'answer_question'"
    ).fetchall() == [(1, "done")]


def test_the_company_can_be_deleted_while_the_model_writes(asha, sold, provider, owner_sql):
    def delete(_):
        path = f"/organisations/{sold}/delete"
        asha.send("POST", path, 204, json={"confirm_name": "Asha's Shop"})
        return HELLO

    provider.says(delete)
    ask(asha, sold)
    assert run_next("assistant") is True
    assert owner_sql.execute("select count(*) from question").fetchone() == (0,)


def test_a_question_whose_worker_died_is_answered_later(asha, sold, provider, owner_sql):
    ask(asha, sold)
    owner_sql.execute(
        "update job set attempts = 1, leased_until = now() + interval '1 minute'"
        " where kind = 'answer_question'"
    )
    assert run_next("assistant") is False
    owner_sql.execute("update job set leased_until = now() - interval '1 second'")
    provider.says(HELLO)
    assert run_next("assistant") is True
    assert answer_text(last(asha, sold)) == HELLO


def test_the_time_to_wait_starts_with_the_waiting(asha, sold, provider, owner_sql):
    """Not with the look-ups before it. Otherwise somebody else asks the model too."""
    ask(asha, sold)
    job = owner_sql.execute("select id from job where kind = 'answer_question'").fetchone()[0]
    with jobs.worker_session(uuid.UUID(sold)) as session:
        session.info["job_id"] = job
        session.execute(text("select pg_sleep(1.5)"))
        with jobs.waiting_outside(session, 10):
            left = owner_sql.execute(
                "select extract(epoch from leased_until - clock_timestamp()) from job"
                " where id = %s",
                (job,),
            ).fetchone()[0]
    assert left > 10 + jobs._MARGIN - 1


def test_an_answer_that_was_interrupted_is_tried_again(asha, sold, provider, monkeypatch):
    _, on_failure = jobs._handlers["answer_question"]

    def die(*_):
        raise KeyboardInterrupt

    ask(asha, sold)
    with monkeypatch.context() as patch:
        patch.setitem(jobs._handlers, "answer_question", (die, on_failure))
        with pytest.raises(KeyboardInterrupt):
            run_next("assistant")
    assert last(asha, sold)["status"] == "waiting"
    provider.says(HELLO)
    run_next("assistant")
    assert answer_text(last(asha, sold)) == HELLO


def test_the_client_is_made_with_our_key(monkeypatch):
    monkeypatch.setattr(get_settings(), "anthropic_api_key", SecretStr("for-anthropic"))
    made = connected()
    assert isinstance(made, Claude) and made.name == "claude-opus-5-6"
    assert (made.client.api_key, made.client.max_retries) == ("for-anthropic", 0)
    monkeypatch.setattr(get_settings(), "gemini_api_key", SecretStr("for-google"))
    made = connected()
    assert isinstance(made, Gemini)
    assert made.names == ["gemini-3.8-flash", "gemini-3.5-flash-lite", "gemini-3.6-flash"]
    assert made.client.headers["x-goog-api-key"] == "for-google"


def connected():
    connection.cache_clear()
    made = connection()
    connection.cache_clear()
    return made
