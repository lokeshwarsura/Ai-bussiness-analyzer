"""Is the service working? For whoever keeps it running, so nothing about a company.

`/health` only says that the API reaches the database. The host restarts the
container when that fails, so a long import must never make it fail.
"""

from datetime import timedelta

from sqlalchemy import text

from app.core.db import app_engine, worker_engine

BEAT_SECONDS = 30.0
SILENT = timedelta(minutes=2)
# Longer than the largest file takes on a small server.
STUCK = timedelta(minutes=15)


def beat() -> None:
    """The worker gives a sign of life, also in the middle of a long job."""
    with worker_engine().begin() as connection:
        connection.execute(
            text(
                "insert into worker_beat default values"
                " on conflict (only_one) do update set beat_at = now()"
            )
        )


def read_status() -> str:
    with app_engine().connect() as connection:
        silent, stuck = connection.execute(
            text(
                "select coalesce((select now() - beat_at from worker_beat) > :silent, true),"
                " coalesce(oldest_wait() > :stuck, false)"
            ),
            {"silent": SILENT, "stuck": STUCK},
        ).one()
    if silent:
        return "worker_silent"
    return "queue_stuck" if stuck else "ok"
