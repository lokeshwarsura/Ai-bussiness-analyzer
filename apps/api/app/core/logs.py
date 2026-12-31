"""Logs without personal data.

The text of an error often holds the value that caused it, such as a cell of a
customer's file. So an error is written with its kind and its place in the code,
and without its text.
"""

import logging
from traceback import TracebackException


class WithoutValues(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        # The record keeps the text of the first handler that wrote the error, and
        # that one may have written the values too.
        record.exc_text = None
        return super().format(record)

    def formatException(self, ei) -> str:
        return "\n".join(_lines(TracebackException(*ei)))


def _lines(problem: TracebackException) -> list[str]:
    lines: list[str] = []
    before = problem.__cause__
    if before is None and not problem.__suppress_context__:
        before = problem.__context__
    if before is not None:
        lines += [*_lines(before), "which led to"]
    lines += [line.rstrip() for line in problem.stack.format()]
    kind = problem.exc_type
    lines.append(f"{kind.__module__}.{kind.__qualname__}")
    for inside in problem.exceptions or []:
        lines += ["with, inside it,", *_lines(inside)]
    return lines


def set_up() -> None:
    """For every handler there is, also those of the web server."""
    written = WithoutValues("%(asctime)s %(levelname)s %(message)s")
    for name in (None, "uvicorn", "uvicorn.error"):
        for handler in logging.getLogger(name).handlers:
            handler.setFormatter(written)
