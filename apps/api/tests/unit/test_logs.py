"""What the server writes down when something breaks. Logs are read by people who
may not see a company's data, so they hold no value from it."""

import io
import logging

import pytest

from app.core.logs import WithoutValues, set_up

SECRET = "asha.rao@example.com paid 4,200"


def write(action) -> str:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(WithoutValues("%(levelname)s %(message)s"))
    log = logging.getLogger("test-of-logs")
    log.addHandler(handler)
    log.propagate = False
    try:
        action()
    except BaseException:
        log.exception("Job %s failed", 7)
    finally:
        log.removeHandler(handler)
    return stream.getvalue()


def simple():
    float(SECRET)


def chained():
    try:
        simple()
    except ValueError as problem:
        raise RuntimeError(f"row 5: {SECRET}") from problem


def during_another():
    try:
        simple()
    except ValueError:
        raise KeyError(SECRET)  # noqa: B904


def several():
    raise ExceptionGroup(SECRET, [ValueError(SECRET), KeyError(SECRET)])


@pytest.mark.parametrize(
    ("action", "kinds"),
    [
        (simple, ["ValueError"]),
        (chained, ["ValueError", "RuntimeError"]),
        (during_another, ["ValueError", "KeyError"]),
        (several, ["ExceptionGroup", "ValueError", "KeyError"]),
    ],
)
def test_an_error_says_where_and_what_kind_but_not_the_value(action, kinds):
    written = write(action)
    assert "ERROR Job 7 failed" in written
    assert "test_logs.py" in written and action.__name__ in written
    for kind in kinds:
        assert kind in written
    for part in ("asha", "example.com", "4,200"):
        assert part not in written


def test_every_handler_of_the_server_is_covered():
    server = logging.getLogger("uvicorn")
    handler = logging.StreamHandler(io.StringIO())
    server.addHandler(handler)
    try:
        set_up()
        assert isinstance(handler.formatter, WithoutValues)
    finally:
        server.removeHandler(handler)
